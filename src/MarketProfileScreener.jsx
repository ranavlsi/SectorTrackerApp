import React, { useState, useEffect, useLayoutEffect, useMemo, useRef } from 'react';
import { createPortal } from 'react-dom';
import {
  RefreshCw,
  Search,
  Layers,
  Activity,
  X,
  BarChart2,
  CheckCircle2,
  XCircle,
  Loader,
  ZoomIn,
  ZoomOut,
  RotateCcw,
  Maximize2,
  Minimize2,
  Radio,
  Info,
} from 'lucide-react';
import TerminalInfoGuide, { MARKET_PROFILE_GUIDE_TABS } from './TerminalInfoGuide';
import './MarketProfileScreener.css';

const PLAYBOOK_FILTERS = [
  { id: 'ALL', label: '🌐 All Setups' },
  { id: 'BALANCE_BREAKOUT_LVN', label: '🚀 Balance Breakout (LVN)' },
  { id: 'VA_MIGRATION_TREND', label: '📈 Higher VA Migration' },
  { id: 'HVN_VAH_PULLBACK', label: '🛡️ HVN / VAH Pullback' },
  { id: 'HVN_VAL_PULLBACK', label: '🧲 HVN / VAL Pullback' },
  { id: 'FAILED_AUCTION_RECLAIM', label: '🪤 Failed Auction Reclaim' },
  { id: 'DOUBLE_DIST_LVN_RECLAIM', label: '⚡ B-Shape LVN Reclaim' },
  { id: 'NVPO_REPAIR_MAGNET', label: '🧲 Naked VPOC Magnet' },
  { id: 'TPO_SIGNALS', label: '📊 Live TPO Signals' },
  { id: 'OTF_CONTROL', label: '🏛️ OTF Controlled' },
  { id: 'DAY_TRADER_BALANCE', label: '⚖️ Day Traders (Balance)' },
  { id: 'UNFINISHED_AUCTION', label: '⚠ Unfinished Auctions' },
  { id: 'ANOMALIES', label: '⚡ Profile Anomalies' },
  { id: 'NEG_GEX_IMBALANCE', label: '🔥 Neg GEX Imbalance' },
  { id: 'APPROACHING_AVWAP', label: '📐 Approaching AVWAP' },
  { id: 'TRAPS', label: '🚫 Traps & Conflicts' },
];

const SHAPE_FILTERS = [
  { id: 'ALL', label: 'All Shapes' },
  { id: 'P_SHAPE', label: 'P-Shape' },
  { id: 'D_SHAPE', label: 'D-Shape' },
  { id: 'B_SHAPE', label: 'B-Shape' },
  { id: 'b_SHAPE', label: 'b-Shape' },
];

const OPEN_TYPE_FILTERS = [
  { id: 'ALL', label: 'All Opens' },
  { id: 'OPEN_DRIVE', label: '🚀 Open-Drive' },
  { id: 'OPEN_TEST_DRIVE', label: '⚡ Open-Test-Drive' },
  { id: 'OPEN_REJECTION_REVERSE', label: '🔄 Open-Rej-Rev' },
  { id: 'OPEN_AUCTION_OUT_VA', label: '🌐 OA-Out' },
  { id: 'OPEN_AUCTION_IN_VA', label: '⚖️ OA-In' },
];

const getOpenTypeStyle = (openType, detail = null) => {
  const code = String(detail?.code || openType || '').toUpperCase();
  const dir = String(detail?.direction || 'NEUTRAL').toUpperCase();
  const isBull = dir === 'BULLISH';
  const isBear = dir === 'BEARISH';
  if (code === 'OPEN_DRIVE') {
    return {
      icon: '🚀',
      label: detail?.label || (isBear ? 'Open-Drive ↓' : 'Open-Drive ↑'),
      short: detail?.short || (isBear ? 'OD ↓' : 'OD ↑'),
      color: isBear ? '#fda4af' : '#34d399',
      bg: isBear ? 'rgba(244,63,94,0.18)' : 'rgba(16,185,129,0.18)',
      border: isBear ? 'rgba(251,113,133,0.52)' : 'rgba(52,211,153,0.52)',
    };
  }
  if (code === 'OPEN_TEST_DRIVE') {
    return {
      icon: '⚡',
      label: detail?.label || (isBear ? 'Open-Test-Drive ↓' : 'Open-Test-Drive ↑'),
      short: detail?.short || (isBear ? 'OTD ↓' : 'OTD ↑'),
      color: isBear ? '#fb7185' : '#6ee7b7',
      bg: isBear ? 'rgba(244,63,94,0.14)' : 'rgba(16,185,129,0.14)',
      border: isBear ? 'rgba(251,113,133,0.42)' : 'rgba(16,185,129,0.42)',
    };
  }
  if (code === 'OPEN_REJECTION_REVERSE') {
    return {
      icon: '🔄',
      label: detail?.label || (isBear ? 'Open-Rej-Rev ↓' : 'Open-Rej-Rev ↑'),
      short: detail?.short || (isBear ? 'ORR ↓' : 'ORR ↑'),
      color: isBear ? '#fdba74' : '#67e8f9',
      bg: isBear ? 'rgba(249,115,22,0.16)' : 'rgba(6,182,212,0.16)',
      border: isBear ? 'rgba(251,146,60,0.46)' : 'rgba(34,211,238,0.46)',
    };
  }
  if (code === 'OPEN_AUCTION_OUT_VA') {
    return {
      icon: '🌐',
      label: detail?.label || 'Open-Auction Out-of-VA',
      short: detail?.short || 'OA-Out',
      color: '#c4b5fd',
      bg: 'rgba(139,92,246,0.16)',
      border: 'rgba(167,139,250,0.44)',
    };
  }
  return {
    icon: '⚖️',
    label: detail?.label || 'Open-Auction In-VA',
    short: detail?.short || 'OA-In',
    color: '#cbd5e1',
    bg: 'rgba(148,163,184,0.12)',
    border: 'rgba(148,163,184,0.36)',
  };
};

const TPO_LETTER_COLORS = {
  A: '#38bdf8',
  B: '#38bdf8',
  C: '#34d399',
  D: '#34d399',
  E: '#a78bfa',
  F: '#a78bfa',
  G: '#fbbf24',
  H: '#fbbf24',
  I: '#fb923c',
  J: '#fb923c',
  K: '#f472b6',
  L: '#f472b6',
  M: '#f87171',
};

const strengthTierColor = (tier) => {
  if (tier === 'FORTRESS') return '#10b981';
  if (tier === 'STRONG') return '#38bdf8';
  if (tier === 'MODERATE') return '#fbbf24';
  return '#94a3b8';
};

function CardMiniProfileSvg({ sparkline }) {
  const closes = sparkline?.closes || [];
  const bins = sparkline?.bins || [];
  if (closes.length < 4) return null;

  const W = 320;
  const H = 84;
  const priceW = 225;
  const histX = 232;
  const histW = 82;

  const allP = [...closes, ...bins.map((b) => b.mid)].filter((v) => Number.isFinite(v) && v > 0);
  if (sparkline?.vah) allP.push(sparkline.vah);
  if (sparkline?.val) allP.push(sparkline.val);
  if (sparkline?.poc) allP.push(sparkline.poc);
  const pMin = Math.min(...allP) * 0.995;
  const pMax = Math.max(...allP) * 1.005;
  const span = Math.max(0.01, pMax - pMin);
  const yOf = (p) => H - 6 - ((p - pMin) / span) * (H - 12);

  const pts = closes
    .map((c, idx) => {
      const x = 4 + (idx / Math.max(1, closes.length - 1)) * (priceW - 8);
      return `${x.toFixed(1)},${yOf(c).toFixed(1)}`;
    })
    .join(' ');

  const maxPct = Math.max(1, ...bins.map((b) => b.pct || 0));
  const vahY = sparkline?.vah ? yOf(sparkline.vah) : null;
  const valY = sparkline?.val ? yOf(sparkline.val) : null;
  const pocY = sparkline?.poc ? yOf(sparkline.poc) : null;
  const nvpY = sparkline?.nvpoc ? yOf(sparkline.nvpoc) : null;

  return (
    <svg viewBox={`0 0 ${W} ${H}`} style={{ width: '100%', height: '84px', background: 'rgba(6, 10, 18, 0.8)', borderRadius: '7px', border: '1px solid rgba(148,163,184,0.12)' }}>
      {vahY !== null && valY !== null && (
        <rect
          x={0}
          y={Math.min(vahY, valY)}
          width={priceW}
          height={Math.max(2, Math.abs(valY - vahY))}
          fill="rgba(56, 189, 248, 0.08)"
        />
      )}
      {vahY !== null && <line x1={0} y1={vahY} x2={W} y2={vahY} stroke="rgba(56, 189, 248, 0.45)" strokeWidth="1" strokeDasharray="3 3" />}
      {valY !== null && <line x1={0} y1={valY} x2={W} y2={valY} stroke="rgba(148, 163, 184, 0.35)" strokeWidth="1" strokeDasharray="3 3" />}
      {pocY !== null && <line x1={0} y1={pocY} x2={W} y2={pocY} stroke="#f59e0b" strokeWidth="1.2" />}
      {nvpY !== null && <line x1={0} y1={nvpY} x2={priceW} y2={nvpY} stroke="#ec4899" strokeWidth="1" strokeDasharray="2 2" />}

      <polyline fill="none" stroke="#38bdf8" strokeWidth="1.8" points={pts} />

      {bins.map((b, i) => {
        const by = yOf(b.mid);
        const bw = Math.max(2, ((b.pct || 0) / maxPct) * histW);
        const fill = b.is_poc ? '#f59e0b' : b.in_va ? 'rgba(56, 189, 248, 0.72)' : 'rgba(100, 116, 139, 0.45)';
        return <rect key={i} x={histX} y={Math.max(2, by - 1.5)} width={bw} height={3} rx={1} fill={fill} />;
      })}
    </svg>
  );
}

function CompositeVolumeProfileChart({
  candles,
  vpData,
  tradePlan,
  developingVa,
  tpo,
  avwapSuite,
  optionsData,
  levelStrength,
  isFullChart = false,
  onToggleFullChart,
}) {
  const [histMode, setHistMode] = useState('TOTAL'); // TOTAL | DELTA
  const [showDevVa, setShowDevVa] = useState(true);
  const [showAvwaps, setShowAvwaps] = useState(true);
  const [showAnomalies, setShowAnomalies] = useState(true);
  const [showWalls, setShowWalls] = useState(true);
  const [hoverInfo, setHoverInfo] = useState(null);
  const [visibleBarsCount, setVisibleBarsCount] = useState(null);
  const [endIdx, setEndIdx] = useState(null);
  const svgRef = useRef(null);
  const dragStartRef = useRef(null);

  const allBars = candles || [];
  const totalBars = allBars.length;
  const lastBarDate = allBars[totalBars - 1]?.date;

  useEffect(() => {
    setVisibleBarsCount(null);
    setEndIdx(null);
    setHoverInfo(null);
  }, [totalBars, lastBarDate]);

  const bins = vpData?.bins || [];
  const effCount = totalBars > 0 ? Math.max(Math.min(15, totalBars), Math.min(totalBars, visibleBarsCount ?? totalBars)) : 0;
  const effEnd = totalBars > 0 ? Math.max(effCount, Math.min(totalBars, endIdx ?? totalBars)) : 0;
  const effStart = Math.max(0, effEnd - effCount);
  const bars = allBars.slice(effStart, effEnd);
  const isZoomed = totalBars >= 15 && effCount < totalBars;

  const W = isFullChart ? 1180 : 820;
  const H = isFullChart ? 560 : 430;
  const leftPad = 14;
  const rightAxisW = 66;
  const histW = isFullChart ? 210 : 160;
  const chartW = W - leftPad - histW - rightAxisW - 14;
  const histX = leftPad + chartW + 8;

  const prices = [];
  let barLo = Infinity;
  let barHi = -Infinity;
  bars.forEach((b) => {
    if (b.low < barLo) barLo = b.low;
    if (b.high > barHi) barHi = b.high;
    prices.push(b.low, b.high);
  });
  const includeLevel = (p) => {
    if (!Number.isFinite(p) || p <= 0) return false;
    if (!isZoomed || !Number.isFinite(barLo) || !Number.isFinite(barHi)) return true;
    return p >= barLo * 0.90 && p <= barHi * 1.10;
  };
  if (includeLevel(vpData?.vah)) prices.push(vpData.vah);
  if (includeLevel(vpData?.val)) prices.push(vpData.val);
  if (includeLevel(vpData?.poc)) prices.push(vpData.poc);
  if (includeLevel(tradePlan?.target_1)) prices.push(tradePlan.target_1);
  if (includeLevel(tradePlan?.invalidation_stop)) prices.push(tradePlan.invalidation_stop);
  const visDevVa = Array.isArray(developingVa) ? developingVa.slice(effStart, effEnd) : [];
  if (showDevVa && visDevVa.length) {
    visDevVa.forEach((d) => {
      if (includeLevel(d?.vah)) prices.push(d.vah);
      if (includeLevel(d?.val)) prices.push(d.val);
    });
  }
  const avwapAnchors = avwapSuite?.anchors || [];
  if (showAvwaps && avwapAnchors.length) {
    avwapAnchors.forEach((anc) => {
      (anc.curve || []).slice(effStart, effEnd).forEach((v) => {
        if (v !== null && v !== undefined && includeLevel(v)) prices.push(v);
      });
    });
  }
  if (showAvwaps && Array.isArray(avwapSuite?.session_vwap_curve)) {
    avwapSuite.session_vwap_curve.slice(effStart, effEnd).forEach((v) => {
      if (v !== null && v !== undefined && includeLevel(v)) prices.push(v);
    });
  }
  if (showAvwaps && Array.isArray(avwapSuite?.wtd_curve)) {
    avwapSuite.wtd_curve.slice(effStart, effEnd).forEach((v) => {
      if (v !== null && v !== undefined && includeLevel(v)) prices.push(v);
    });
  }
  const lastClose = bars[bars.length - 1]?.close || allBars[totalBars - 1]?.close || 0;
  if (showWalls && lastClose > 0) {
    if (optionsData?.call_wall && (isZoomed ? includeLevel(optionsData.call_wall) : Math.abs(optionsData.call_wall - lastClose) / lastClose <= 0.22)) {
      prices.push(optionsData.call_wall);
    }
    if (optionsData?.put_wall && (isZoomed ? includeLevel(optionsData.put_wall) : Math.abs(optionsData.put_wall - lastClose) / lastClose <= 0.22)) {
      prices.push(optionsData.put_wall);
    }
  }

  const pMin = prices.length ? Math.min(...prices) * 0.992 : 0;
  const pMax = prices.length ? Math.max(...prices) * 1.008 : 1;
  const pSpan = Math.max(0.01, pMax - pMin);
  const topPad = 20;
  const plotH = H - 44;
  const yOf = (p) => H - 24 - ((p - pMin) / pSpan) * plotH;
  const priceOfY = (y) => pMin + ((H - 24 - y) / plotH) * pSpan;

  const barStep = chartW / Math.max(1, bars.length);
  const candleW = Math.max(2, Math.min(isFullChart ? 16 : 12, barStep * 0.68));
  const maxVolPct = Math.max(1, ...bins.map((b) => b.vol_pct || 0));
  const visBins = bins.filter((b) => b.price_mid >= pMin && b.price_mid <= pMax);
  const binH = Math.max(3, plotH / Math.max(12, visBins.length || bins.length) - 1);

  const gridTicks = [0, 0.25, 0.5, 0.75, 1.0].map((f) => pMin + pSpan * f);
  const vahY = vpData?.vah && vpData.vah >= pMin && vpData.vah <= pMax ? yOf(vpData.vah) : null;
  const valY = vpData?.val && vpData.val >= pMin && vpData.val <= pMax ? yOf(vpData.val) : null;
  const pocY = vpData?.poc && vpData.poc >= pMin && vpData.poc <= pMax ? yOf(vpData.poc) : null;
  const t1Y = tradePlan?.target_1 && tradePlan.target_1 >= pMin && tradePlan.target_1 <= pMax ? yOf(tradePlan.target_1) : null;
  const stopY = tradePlan?.invalidation_stop && tradePlan.invalidation_stop >= pMin && tradePlan.invalidation_stop <= pMax ? yOf(tradePlan.invalidation_stop) : null;
  const wkHiY = tpo?.week_high && tpo.week_high >= pMin && tpo.week_high <= pMax ? yOf(tpo.week_high) : null;
  const wkLoY = tpo?.week_low && tpo.week_low >= pMin && tpo.week_low <= pMax ? yOf(tpo.week_low) : null;
  const sessVwapVal = avwapSuite?.session_vwap ?? tpo?.session_vwap;
  const wtdVwapVal = avwapSuite?.wtd_avwap ?? tpo?.wtd_avwap;
  const callWallVal = optionsData?.call_wall;
  const callWallY = showWalls && callWallVal && callWallVal >= pMin && callWallVal <= pMax ? yOf(callWallVal) : null;
  const putWallVal = optionsData?.put_wall;
  const putWallY = showWalls && putWallVal && putWallVal >= pMin && putWallVal <= pMax ? yOf(putWallVal) : null;
  const maxPainVal = optionsData?.max_pain;
  const maxPainY = showWalls && maxPainVal && maxPainVal >= pMin && maxPainVal <= pMax ? yOf(maxPainVal) : null;

  const chartAnomalies = useMemo(() => {
    if (!showAnomalies || !tpo?.anomalies?.length || totalBars < 5) return [];
    const visible = tpo.anomalies
      .filter((a) => a?.price != null && a.price >= pMin && a.price <= pMax)
      .slice(0, 7);
    const placedYs = [];
    return visible.map((a) => {
      const rawY = H - 24 - ((a.price - pMin) / pSpan) * plotH;
      let labelY = rawY;
      for (let stepTry = 0; stepTry < 6; stepTry++) {
        if (placedYs.every((py) => Math.abs(py - labelY) >= 13)) break;
        labelY = rawY - (stepTry % 2 === 0 ? 1 : -1) * (Math.floor(stepTry / 2) + 1) * 13;
      }
      labelY = Math.max(topPad + 11, Math.min(H - 28, labelY));
      placedYs.push(labelY);
      const col =
        a.type?.includes('POOR') || a.type?.includes('WEAK')
          ? '#fb7185'
          : a.type === 'SINGLE_PRINT' || a.type === 'PROMINENT_POC'
          ? '#fbbf24'
          : a.type === 'POC_VOL_DIVERGENCE'
          ? '#c084fc'
          : '#fb923c';
      return {
        ...a,
        rawY,
        labelY,
        col,
        shortText: `${a.badge} $${Number(a.price).toFixed(2)}`,
      };
    });
  }, [showAnomalies, tpo, pMin, pMax, pSpan, plotH, H, totalBars]);

  const avwapPolylines = useMemo(() => {
    if (!showAvwaps || !avwapAnchors.length || totalBars < 5) return [];
    return avwapAnchors
      .map((anc) => {
        const pts = [];
        let lastCx = null;
        let lastCy = null;
        (anc.curve || []).slice(effStart, effEnd).forEach((val, idx) => {
          if (val === null || val === undefined || !Number.isFinite(val)) return;
          const cx = Number((leftPad + idx * barStep + barStep / 2).toFixed(1));
          const cy = Number((H - 24 - ((val - pMin) / pSpan) * plotH).toFixed(1));
          pts.push(`${cx},${cy}`);
          lastCx = cx;
          lastCy = cy;
        });
        return {
          key: anc.key,
          label: anc.label,
          shortLabel:
            anc.key === 'ytd'
              ? 'YTD'
              : anc.key === 'swing_low'
              ? 'SwLo'
              : anc.key === 'swing_high'
              ? 'SwHi'
              : anc.key === 'max_vol'
              ? 'MaxV'
              : '21D',
          color: anc.color || '#38bdf8',
          price: anc.price,
          approachingStatus: anc.approaching_status || null,
          directionLabel: anc.direction_label || null,
          points: pts.join(' '),
          lastCx,
          lastCy,
        };
      })
      .filter((a) => a.points.length > 0);
  }, [showAvwaps, avwapAnchors, effStart, effEnd, barStep, pMin, pSpan, plotH, H, totalBars]);

  const sessVwapCurvePts = useMemo(() => {
    if (!showAvwaps || totalBars < 2) return null;
    const raw = Array.isArray(avwapSuite?.session_vwap_curve) ? avwapSuite.session_vwap_curve : [];
    const pts = [];
    let lastCx = null;
    let lastCy = null;
    raw.slice(effStart, effEnd).forEach((val, idx) => {
      if (val === null || val === undefined || !Number.isFinite(val)) return;
      if (val < pMin || val > pMax) return;
      const cx = Number((leftPad + idx * barStep + barStep / 2).toFixed(1));
      const cy = Number((H - 24 - ((val - pMin) / pSpan) * plotH).toFixed(1));
      pts.push(`${cx},${cy}`);
      lastCx = cx;
      lastCy = cy;
    });
    if (pts.length < 2) return null;
    return { points: pts.join(' '), lastCx, lastCy };
  }, [showAvwaps, avwapSuite, effStart, effEnd, barStep, pMin, pMax, pSpan, plotH, H, totalBars]);

  const wtdVwapCurvePts = useMemo(() => {
    if (!showAvwaps || totalBars < 2) return null;
    const raw = Array.isArray(avwapSuite?.wtd_curve) ? avwapSuite.wtd_curve : [];
    const pts = [];
    let lastCx = null;
    let lastCy = null;
    raw.slice(effStart, effEnd).forEach((val, idx) => {
      if (val === null || val === undefined || !Number.isFinite(val)) return;
      if (val < pMin || val > pMax) return;
      const cx = Number((leftPad + idx * barStep + barStep / 2).toFixed(1));
      const cy = Number((H - 24 - ((val - pMin) / pSpan) * plotH).toFixed(1));
      pts.push(`${cx},${cy}`);
      lastCx = cx;
      lastCy = cy;
    });
    if (pts.length < 2) return null;
    return { points: pts.join(' '), lastCx, lastCy };
  }, [showAvwaps, avwapSuite, effStart, effEnd, barStep, pMin, pMax, pSpan, plotH, H, totalBars]);

  if (totalBars < 5) {
    return <div style={{ color: '#94a3b8', padding: '2rem', textAlign: 'center' }}>No daily candle history available.</div>;
  }

  // Developing 21D VA polylines sliced to visible window
  const devVahPts = [];
  const devPocPts = [];
  const devValPts = [];
  if (showDevVa && Array.isArray(developingVa) && developingVa.length === totalBars) {
    visDevVa.forEach((d, idx) => {
      if (!d) return;
      const cx = (leftPad + idx * barStep + barStep / 2).toFixed(1);
      if (d.vah) devVahPts.push(`${cx},${yOf(d.vah).toFixed(1)}`);
      if (d.poc) devPocPts.push(`${cx},${yOf(d.poc).toFixed(1)}`);
      if (d.val) devValPts.push(`${cx},${yOf(d.val).toFixed(1)}`);
    });
  }

  const handleZoomIn = () => {
    const next = Math.max(Math.min(15, totalBars), Math.round(effCount * 0.7));
    setVisibleBarsCount(next >= totalBars ? null : next);
    setEndIdx(effEnd);
  };

  const handleZoomOut = () => {
    const next = Math.min(totalBars, Math.round(effCount * 1.45));
    if (next >= totalBars) {
      setVisibleBarsCount(null);
      setEndIdx(null);
    } else {
      setVisibleBarsCount(next);
      setEndIdx(Math.max(next, effEnd));
    }
  };

  const handleSetWindow = (nBars) => {
    if (nBars == null || nBars >= totalBars) {
      setVisibleBarsCount(null);
      setEndIdx(null);
    } else {
      setVisibleBarsCount(Math.max(15, nBars));
      setEndIdx(null);
    }
  };

  const handlePan = (dir) => {
    if (!isZoomed) return;
    const stepBars = Math.max(5, Math.round(effCount * 0.25));
    const nextEnd = Math.max(effCount, Math.min(totalBars, effEnd + dir * stepBars));
    setEndIdx(nextEnd);
  };

  const handleResetZoom = () => {
    setVisibleBarsCount(null);
    setEndIdx(null);
  };

  const handleMouseDown = (e) => {
    if (!isZoomed) return;
    dragStartRef.current = { clientX: e.clientX, startEnd: effEnd };
  };

  const handleMouseUp = () => {
    dragStartRef.current = null;
  };

  const handleMouseMove = (e) => {
    if (dragStartRef.current && svgRef.current && isZoomed) {
      const rect = svgRef.current.getBoundingClientRect();
      const pxDelta = e.clientX - dragStartRef.current.clientX;
      const svgDelta = (pxDelta / Math.max(1, rect.width)) * W;
      const barShift = Math.round(svgDelta / Math.max(1, barStep));
      const nextEnd = Math.max(effCount, Math.min(totalBars, dragStartRef.current.startEnd - barShift));
      if (nextEnd !== effEnd) setEndIdx(nextEnd);
    }
    if (!svgRef.current) return;
    const rect = svgRef.current.getBoundingClientRect();
    const relX = ((e.clientX - rect.left) / Math.max(1, rect.width)) * W;
    const relY = ((e.clientY - rect.top) / Math.max(1, rect.height)) * H;
    if (relY < topPad || relY > H - 24 || relX < leftPad || relX > W - rightAxisW) {
      setHoverInfo(null);
      return;
    }
    const cIdx = Math.max(0, Math.min(bars.length - 1, Math.floor((relX - leftPad) / barStep)));
    const hoveredP = priceOfY(relY);
    let nearestBin = null;
    let bestDiff = Infinity;
    bins.forEach((b) => {
      const diff = Math.abs(b.price_mid - hoveredP);
      if (diff < bestDiff) {
        bestDiff = diff;
        nearestBin = b;
      }
    });
    setHoverInfo({
      svgX: Math.min(leftPad + chartW, Math.max(leftPad, relX)),
      svgY: relY,
      barIdx: cIdx,
      hoveredPrice: hoveredP,
      candle: bars[cIdx],
      bin: nearestBin,
    });
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '0.6rem' }}>
      {/* Interactive Mode Controls */}
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.45rem' }}>
        <div style={{ display: 'flex', gap: '0.35rem', flexWrap: 'wrap' }}>
          <button
            type="button"
            className={`mp-pill ${histMode === 'TOTAL' ? 'active' : ''}`}
            onClick={() => setHistMode('TOTAL')}
          >
            📊 Total Volume
          </button>
          <button
            type="button"
            className={`mp-pill ${histMode === 'DELTA' ? 'active' : ''}`}
            onClick={() => setHistMode('DELTA')}
          >
            ⚖️ Buy/Sell Delta {vpData?.net_delta_pct !== undefined ? `(${vpData.net_delta_pct >= 0 ? '+' : ''}${vpData.net_delta_pct}%)` : ''}
          </button>
          <button
            type="button"
            className={`mp-pill ${showDevVa ? 'active' : ''}`}
            onClick={() => setShowDevVa((v) => !v)}
          >
            〰️ Developing 21D VA Curve
          </button>
          <button
            type="button"
            className={`mp-pill ${showAvwaps ? 'active' : ''}`}
            onClick={() => setShowAvwaps((v) => !v)}
          >
            📐 AVWAPs
          </button>
          <button
            type="button"
            className={`mp-pill ${showAnomalies ? 'active' : ''}`}
            onClick={() => setShowAnomalies((v) => !v)}
          >
            ⚡ Anomalies ({(tpo?.anomalies || []).length})
          </button>
          <button
            type="button"
            className={`mp-pill ${showWalls ? 'active' : ''}`}
            onClick={() => setShowWalls((v) => !v)}
          >
            🧱 Put/Call Walls
          </button>
        </div>
        {vpData && (
          <span style={{ fontSize: '0.73rem', fontFamily: 'monospace', color: '#94a3b8' }}>
            Shape: <strong style={{ color: '#38bdf8' }}>{vpData.shape_label}</strong> • VA Width {vpData.va_width_pct}% • POC Δ{' '}
            <strong style={{ color: (vpData.poc_delta_pct || 0) >= 0 ? '#34d399' : '#fb7185' }}>
              {(vpData.poc_delta_pct || 0) >= 0 ? '+' : ''}
              {vpData.poc_delta_pct ?? 0}%
            </strong>
          </span>
        )}
      </div>

      {/* Zoom, Window & Full Chart Toolbar */}
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.45rem' }}>
        <div className="mp-zoom-group">
          <button
            type="button"
            className="mp-zoom-btn"
            onClick={handleZoomIn}
            disabled={effCount <= 15}
            title="Zoom In (fewer candles)"
          >
            <ZoomIn size={12} /> Zoom +
          </button>
          <button
            type="button"
            className="mp-zoom-btn"
            onClick={handleZoomOut}
            disabled={!isZoomed}
            title="Zoom Out (more candles)"
          >
            <ZoomOut size={12} /> Zoom −
          </button>
          {[
            { n: 30, label: '30D' },
            { n: 60, label: '60D' },
            { n: totalBars, label: 'ALL' },
          ].map((win) => {
            const isAct = win.n >= totalBars ? !isZoomed : effCount === win.n && effEnd === totalBars;
            return (
              <button
                key={win.label}
                type="button"
                className={`mp-zoom-btn ${isAct ? 'active' : ''}`}
                onClick={() => handleSetWindow(win.n)}
              >
                {win.label}
              </button>
            );
          })}
          {isZoomed && (
            <>
              <button
                type="button"
                className="mp-zoom-btn"
                onClick={() => handlePan(-1)}
                disabled={effStart <= 0}
                title="Pan Left (Earlier)"
              >
                ◀
              </button>
              <button
                type="button"
                className="mp-zoom-btn"
                onClick={() => handlePan(1)}
                disabled={effEnd >= totalBars}
                title="Pan Right (Latest)"
              >
                ▶
              </button>
              <button
                type="button"
                className="mp-zoom-btn"
                onClick={handleResetZoom}
                title="Reset Zoom"
              >
                <RotateCcw size={11} /> Reset
              </button>
            </>
          )}
        </div>
        <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', flexWrap: 'wrap' }}>
          <span style={{ fontSize: '0.68rem', fontFamily: 'monospace', color: isZoomed ? '#67e8f9' : '#64748b' }}>
            {effCount}D ({bars[0]?.date?.slice(5)} → {bars[bars.length - 1]?.date?.slice(5)}){isZoomed ? ' · drag to pan' : ''}
          </span>
          {onToggleFullChart && (
            <button
              type="button"
              className={`mp-pill ${isFullChart ? 'active' : ''}`}
              onClick={onToggleFullChart}
              style={{ fontSize: '0.68rem', padding: '0.2rem 0.55rem', display: 'inline-flex', alignItems: 'center', gap: '4px' }}
              title="Toggle Full Chart View (Esc to exit)"
            >
              {isFullChart ? <><Minimize2 size={12} /> Exit Full</> : <><Maximize2 size={12} /> Full Chart</>}
            </button>
          )}
        </div>
      </div>

      <div className="mp-chart-wrap">
        {hoverInfo && (
          <div className="mp-svg-hud">
            <div style={{ color: '#7dd3fc', fontWeight: 800 }}>
              {hoverInfo.candle?.date} • Close ${hoverInfo.candle?.close} (O ${hoverInfo.candle?.open} H ${hoverInfo.candle?.high} L ${hoverInfo.candle?.low})
            </div>
            <div>
              Cursor: <strong style={{ color: '#f8fafc' }}>${hoverInfo.hoveredPrice.toFixed(2)}</strong>
              {hoverInfo.bin && (
                <>
                  {' '}• Bin ${hoverInfo.bin.price_mid} • Vol {hoverInfo.bin.vol_pct}% • Delta{' '}
                  <strong style={{ color: (hoverInfo.bin.delta_pct || 0) >= 0 ? '#34d399' : '#fb7185' }}>
                    {(hoverInfo.bin.delta_pct || 0) >= 0 ? '+' : ''}
                    {hoverInfo.bin.delta_pct ?? 0}%
                  </strong>
                  {hoverInfo.bin.is_poc ? ' [POC]' : hoverInfo.bin.is_hvn ? ' [HVN]' : hoverInfo.bin.is_lvn ? ' [LVN]' : ''}
                </>
              )}
            </div>
            {showAvwaps && avwapAnchors.length > 0 && (
              <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap', fontSize: '0.66rem', color: '#94a3b8' }}>
                {avwapAnchors.map((anc) => {
                  const v = anc.curve?.[effStart + hoverInfo.barIdx];
                  if (v === null || v === undefined) return null;
                  return (
                    <span key={anc.key} style={{ color: anc.color }}>
                      {anc.label}: ${Number(v).toFixed(2)}
                    </span>
                  );
                })}
              </div>
            )}
          </div>
        )}

        <svg
          ref={svgRef}
          viewBox={`0 0 ${W} ${H}`}
          onMouseDown={handleMouseDown}
          onMouseUp={handleMouseUp}
          onMouseMove={handleMouseMove}
          onMouseLeave={() => { dragStartRef.current = null; setHoverInfo(null); }}
          style={{ display: 'block', width: '100%', height: 'auto', maxHeight: isFullChart ? '68vh' : undefined, background: '#070b13', borderRadius: '8px', border: '1px solid rgba(148,163,184,0.14)', cursor: isZoomed ? 'grab' : 'crosshair', userSelect: 'none' }}
        >
          <defs>
            <clipPath id="mp-vp-plot-clip">
              <rect x={leftPad} y={topPad} width={W - leftPad - rightAxisW} height={plotH} />
            </clipPath>
          </defs>
          {gridTicks.map((gp, idx) => {
            const gy = yOf(gp);
            return (
              <g key={idx}>
                <line x1={leftPad} y1={gy} x2={W - rightAxisW} y2={gy} stroke="rgba(148,163,184,0.08)" />
                <text x={W - rightAxisW + 6} y={gy + 3} fill="#64748b" fontSize="10" fontFamily="monospace">
                  ${gp.toFixed(2)}
                </text>
              </g>
            );
          })}

          {vahY !== null && valY !== null && (
            <rect
              x={leftPad}
              y={Math.min(vahY, valY)}
              width={chartW + histW + 8}
              height={Math.max(2, Math.abs(valY - vahY))}
              fill="rgba(56, 189, 248, 0.06)"
            />
          )}

          <g clipPath="url(#mp-vp-plot-clip)">
          {/* Developing 21D Value Area Curves */}
          {showDevVa && devVahPts.length > 2 && (
            <g>
              <polyline fill="none" stroke="rgba(56, 189, 248, 0.5)" strokeWidth="1.2" strokeDasharray="3 3" points={devVahPts.join(' ')} />
              <polyline fill="none" stroke="rgba(251, 191, 36, 0.72)" strokeWidth="1.3" strokeDasharray="4 2" points={devPocPts.join(' ')} />
              <polyline fill="none" stroke="rgba(148, 163, 184, 0.45)" strokeWidth="1.1" strokeDasharray="3 3" points={devValPts.join(' ')} />
            </g>
          )}

          {/* Anchored VWAP Curves (YTD, Swing Low, Swing High, Max-Vol, 21D) */}
          {showAvwaps && avwapPolylines.map((ap) => {
            const isApp = Boolean(ap.approachingStatus);
            const sw = ap.approachingStatus === 'AT_LEVEL' ? 2.4 : isApp ? 1.9 : 1.45;
            return (
              <g key={ap.key} pointerEvents="none">
                <polyline fill="none" stroke={ap.color} strokeWidth={sw} opacity={isApp ? '1' : '0.88'} points={ap.points} />
                {isApp && ap.lastCx !== null && ap.lastCy !== null && (
                  <circle cx={ap.lastCx} cy={ap.lastCy} r="4" fill={ap.color} stroke="#0f172a" strokeWidth="1.2" />
                )}
                {ap.lastCx !== null && ap.lastCy !== null && (
                  <text
                    x={Math.min(histX - 40, ap.lastCx + 5)}
                    y={Math.max(topPad + 9, Math.min(H - 27, ap.lastCy + 3))}
                    fill={ap.color}
                    fontSize={isApp ? '9' : '8.5'}
                    fontFamily="monospace"
                    fontWeight={isApp ? '900' : '800'}
                  >
                    {isApp ? `⚡${ap.shortLabel}` : ap.shortLabel}
                  </text>
                )}
              </g>
            );
          })}

          {/* Volume Profile / Buy-Sell Delta Histogram on Right */}
          {visBins.map((b, i) => {
            const by = yOf(b.price_mid);
            const bw = Math.max(3, ((b.vol_pct || 0) / maxVolPct) * histW);
            let fill = 'rgba(100, 116, 139, 0.42)';
            if (histMode === 'DELTA') {
              const dPct = b.delta_pct || 0;
              if (dPct >= 5) fill = 'rgba(16, 185, 129, 0.78)';
              else if (dPct <= -5) fill = 'rgba(244, 63, 94, 0.78)';
              else fill = 'rgba(148, 163, 184, 0.45)';
            } else {
              if (b.is_poc) fill = '#f59e0b';
              else if (b.is_hvn) fill = '#34d399';
              else if (b.is_lvn) fill = 'rgba(244, 63, 94, 0.45)';
              else if (b.in_va) fill = 'rgba(56, 189, 248, 0.65)';
            }
            return (
              <rect
                key={i}
                x={histX}
                y={by - binH / 2}
                width={bw}
                height={binH}
                rx={1.5}
                fill={fill}
                stroke={b.is_poc && histMode === 'DELTA' ? '#fbbf24' : 'none'}
                strokeWidth={b.is_poc && histMode === 'DELTA' ? 1.2 : 0}
              />
            );
          })}

          {/* Candlesticks */}
          {bars.map((b, idx) => {
            const cx = leftPad + idx * barStep + barStep / 2;
            const isUp = b.close >= b.open;
            const col = isUp ? '#10b981' : '#ef4444';
            const yHi = yOf(b.high);
            const yLo = yOf(b.low);
            const yTop = yOf(Math.max(b.open, b.close));
            const yBot = yOf(Math.min(b.open, b.close));
            return (
              <g key={idx}>
                <line x1={cx} y1={yHi} x2={cx} y2={yLo} stroke={col} strokeWidth="1" />
                <rect x={cx - candleW / 2} y={yTop} width={candleW} height={Math.max(1.5, yBot - yTop)} fill={col} />
              </g>
            );
          })}
          </g>

          {/* Key Value Area + Trade Plan Lines */}
          {vahY !== null && (() => {
            const vahSt = levelStrength?.vah;
            const vahW = vahSt?.thickness || 1.2;
            const vahTag = vahSt ? ` · ${vahSt.tier} ${vahSt.score}` : '';
            return (
              <g>
                <line x1={leftPad} y1={vahY} x2={W - rightAxisW} y2={vahY} stroke="#38bdf8" strokeWidth={vahW} strokeDasharray={vahW >= 2.8 ? undefined : '5 3'} />
                <text x={leftPad + 4} y={vahY - 4} fill="#38bdf8" fontSize="9.8" fontFamily="monospace" fontWeight="bold">
                  VAH ${vpData.vah}{vahTag}
                </text>
              </g>
            );
          })()}
          {pocY !== null && (
            <g>
              <line x1={leftPad} y1={pocY} x2={W - rightAxisW} y2={pocY} stroke="#f59e0b" strokeWidth="1.5" />
              <text x={leftPad + 4} y={pocY - 4} fill="#fbbf24" fontSize="10" fontFamily="monospace" fontWeight="bold">
                VPOC ${vpData.poc}
              </text>
            </g>
          )}
          {valY !== null && (() => {
            const valSt = levelStrength?.val;
            const valW = valSt?.thickness || 1.2;
            const valTag = valSt ? ` · ${valSt.tier} ${valSt.score}` : '';
            return (
              <g>
                <line x1={leftPad} y1={valY} x2={W - rightAxisW} y2={valY} stroke="#94a3b8" strokeWidth={valW} strokeDasharray={valW >= 2.8 ? undefined : '5 3'} />
                <text x={leftPad + 4} y={valY + 11} fill="#cbd5e1" fontSize="9.8" fontFamily="monospace" fontWeight="bold">
                  VAL ${vpData.val}{valTag}
                </text>
              </g>
            );
          })()}
          {t1Y !== null && (
            <g>
              <line x1={leftPad} y1={t1Y} x2={histX} y2={t1Y} stroke="#10b981" strokeWidth="1" strokeDasharray="2 3" />
              <text x={histX - 82} y={Math.max(topPad + 10, t1Y - 4)} fill="#34d399" fontSize="9.5" fontFamily="monospace">
                T1 ${tradePlan.target_1}
              </text>
            </g>
          )}
          {stopY !== null && (
            <g>
              <line x1={leftPad} y1={stopY} x2={histX} y2={stopY} stroke="#f43f5e" strokeWidth="1" strokeDasharray="2 3" />
              <text x={histX - 88} y={Math.min(H - 28, stopY + 11)} fill="#fb7185" fontSize="9.5" fontFamily="monospace">
                Stop ${tradePlan.invalidation_stop}
              </text>
            </g>
          )}
          {wkHiY !== null && (
            <g>
              <line x1={leftPad} y1={wkHiY} x2={histX} y2={wkHiY} stroke="#38bdf8" strokeWidth="1" strokeDasharray="6 3" opacity="0.8" />
              <text x={histX - 92} y={Math.max(topPad + 10, wkHiY - 4)} fill="#7dd3fc" fontSize="9.5" fontFamily="monospace" fontWeight="bold">
                WK HI ${tpo.week_high}
              </text>
            </g>
          )}
          {wkLoY !== null && (
            <g>
              <line x1={leftPad} y1={wkLoY} x2={histX} y2={wkLoY} stroke="#38bdf8" strokeWidth="1" strokeDasharray="6 3" opacity="0.8" />
              <text x={histX - 92} y={Math.min(H - 28, wkLoY + 11)} fill="#7dd3fc" fontSize="9.5" fontFamily="monospace" fontWeight="bold">
                WK LO ${tpo.week_low}
              </text>
            </g>
          )}
          {maxPainY !== null && (
            <g>
              <line x1={leftPad} y1={maxPainY} x2={W - rightAxisW} y2={maxPainY} stroke="#f472b6" strokeWidth="1.15" strokeDasharray="4 4" opacity="0.85" />
              <text x={leftPad + 110} y={Math.max(topPad + 10, maxPainY - 4)} fill="#f472b6" fontSize="9.5" fontFamily="monospace" fontWeight="bold">
                MAX PAIN ${maxPainVal}
              </text>
            </g>
          )}
          {callWallY !== null && (() => {
            const cwThick = optionsData?.call_wall_thickness || 2;
            const cwTier = optionsData?.call_wall_tier || 'WALL';
            const cwGex = optionsData?.call_wall_gex_m != null ? `$${optionsData.call_wall_gex_m}M` : '';
            const cwShort = optionsData?.call_wall_gamma_short || '';
            const cwLabel = `CW $${Number(callWallVal).toFixed(2)} · ${cwTier}${cwGex ? ` · ${cwGex} GEX` : ''}${cwShort ? ` · ${cwShort}` : ''}`;
            const cwBoxW = Math.min(340, Math.max(125, cwLabel.length * 5.4 + 12));
            return (
              <g>
                <line
                  x1={leftPad}
                  y1={callWallY}
                  x2={W - rightAxisW}
                  y2={callWallY}
                  stroke="#10b981"
                  strokeWidth={cwThick}
                  strokeDasharray={cwThick >= 4 ? undefined : '7 3'}
                />
                <rect x={leftPad + 76} y={Math.max(topPad + 2, callWallY - 15)} width={cwBoxW} height={14} rx="3" fill="rgba(6, 78, 59, 0.9)" stroke="#10b981" strokeWidth="0.9" />
                <text x={leftPad + 81} y={Math.max(topPad + 12, callWallY - 5)} fill="#6ee7b7" fontSize="8.6" fontFamily="monospace" fontWeight="900">
                  {cwLabel}
                </text>
              </g>
            );
          })()}
          {putWallY !== null && (() => {
            const pwThick = optionsData?.put_wall_thickness || 2;
            const pwTier = optionsData?.put_wall_tier || 'WALL';
            const pwGex = optionsData?.put_wall_gex_m != null ? `$${optionsData.put_wall_gex_m}M` : '';
            const pwShort = optionsData?.put_wall_gamma_short || '';
            const pwLabel = `PW $${Number(putWallVal).toFixed(2)} · ${pwTier}${pwGex ? ` · ${pwGex} GEX` : ''}${pwShort ? ` · ${pwShort}` : ''}`;
            const pwBoxW = Math.min(340, Math.max(125, pwLabel.length * 5.4 + 12));
            return (
              <g>
                <line
                  x1={leftPad}
                  y1={putWallY}
                  x2={W - rightAxisW}
                  y2={putWallY}
                  stroke="#f43f5e"
                  strokeWidth={pwThick}
                  strokeDasharray={pwThick >= 4 ? undefined : '7 3'}
                />
                <rect x={leftPad + 76} y={Math.min(H - 39, putWallY + 2)} width={pwBoxW} height={14} rx="3" fill="rgba(76, 5, 25, 0.9)" stroke="#f43f5e" strokeWidth="0.9" />
                <text x={leftPad + 81} y={Math.min(H - 28, putWallY + 12)} fill="#fecdd3" fontSize="8.6" fontFamily="monospace" fontWeight="900">
                  {pwLabel}
                </text>
              </g>
            );
          })()}
          {/* Session VWAP & WTD AVWAP Plotted as Continuous Curves (No Flat Horizontal Lines) */}
          {sessVwapCurvePts && (
            <g pointerEvents="none">
              <polyline
                fill="none"
                stroke="#14b8a6"
                strokeWidth="2.0"
                points={sessVwapCurvePts.points}
              />
              {sessVwapCurvePts.lastCx !== null && sessVwapCurvePts.lastCy !== null && (
                <>
                  <circle cx={sessVwapCurvePts.lastCx} cy={sessVwapCurvePts.lastCy} r="3.2" fill="#14b8a6" stroke="#042f2e" strokeWidth="1.2" />
                  <text
                    x={Math.min(histX - 88, sessVwapCurvePts.lastCx + 5)}
                    y={Math.max(topPad + 10, sessVwapCurvePts.lastCy - 4)}
                    fill="#5eead4"
                    fontSize="8.8"
                    fontFamily="monospace"
                    fontWeight="800"
                  >
                    〜S-VWAP ${Number(sessVwapVal ?? 0).toFixed(2)}
                  </text>
                </>
              )}
            </g>
          )}
          {wtdVwapCurvePts && (
            <g pointerEvents="none">
              <polyline
                fill="none"
                stroke="#818cf8"
                strokeWidth="1.65"
                strokeDasharray="4 2"
                points={wtdVwapCurvePts.points}
              />
              {wtdVwapCurvePts.lastCx !== null && wtdVwapCurvePts.lastCy !== null && (
                <>
                  <circle cx={wtdVwapCurvePts.lastCx} cy={wtdVwapCurvePts.lastCy} r="2.8" fill="#818cf8" stroke="#0f172a" strokeWidth="1" />
                  <text
                    x={Math.min(histX - 72, wtdVwapCurvePts.lastCx + 5)}
                    y={Math.min(H - 27, wtdVwapCurvePts.lastCy + 11)}
                    fill="#a5b4fc"
                    fontSize="8.4"
                    fontFamily="monospace"
                    fontWeight="800"
                  >
                    ╌WTD ${Number(wtdVwapVal ?? 0).toFixed(2)}
                  </text>
                </>
              )}
            </g>
          )}

          {/* On-Chart Market Profile Anomalies (Single Print Zones, Pinch/Ledge/Poor/Weak Rays & Badges) */}
          {showAnomalies && (tpo?.single_prints || []).map((sp, spi) => {
            if (sp.high < pMin || sp.low > pMax) return null;
            const yTop = Math.max(topPad, yOf(Math.min(pMax, sp.high)));
            const yBot = Math.min(H - 24, yOf(Math.max(pMin, sp.low)));
            return (
              <g key={`sp-${spi}`} pointerEvents="none">
                <rect
                  x={leftPad + chartW * 0.55}
                  y={yTop}
                  width={chartW * 0.45 + histW + 8}
                  height={Math.max(4, yBot - yTop)}
                  fill="rgba(251, 191, 36, 0.14)"
                  stroke="rgba(251, 191, 36, 0.6)"
                  strokeWidth="0.9"
                  strokeDasharray="3 2"
                />
              </g>
            );
          })}
          {showAnomalies && chartAnomalies.map((anom, ai) => {
            const xStart = leftPad + chartW * 0.52;
            const pillW = Math.min(138, anom.shortText.length * 5.6 + 12);
            const pillX = Math.max(xStart, histX - pillW - 6);
            const tipText = `${anom.badge} $${Number(anom.price).toFixed(2)}${anom.evidence_tag ? ` (${anom.evidence_tag})` : ''}\nWhy: ${anom.why_anomaly || anom.detail || ''}${anom.auction_implication ? `\nImplication: ${anom.auction_implication}` : ''}`;
            return (
              <g key={`anom-${ai}`}>
                <line x1={xStart} y1={anom.rawY} x2={W - rightAxisW} y2={anom.rawY} stroke={anom.col} strokeWidth="1.15" strokeDasharray="3 2" opacity="0.88" pointerEvents="none" />
                <polygon
                  points={`${histX - 4},${anom.rawY} ${histX},${anom.rawY - 3.5} ${histX + 4},${anom.rawY} ${histX},${anom.rawY + 3.5}`}
                  fill={anom.col}
                  pointerEvents="none"
                />
                <g pointerEvents="all" style={{ cursor: 'help' }}>
                  <title>{tipText}</title>
                  <rect
                    x={pillX}
                    y={anom.labelY - 10}
                    width={pillW}
                    height={12}
                    rx="3"
                    fill="rgba(9,13,22,0.9)"
                    stroke={anom.col}
                    strokeWidth="0.8"
                  />
                  <text x={pillX + 5} y={anom.labelY - 1.5} fill={anom.col} fontSize="8.2" fontFamily="monospace" fontWeight="900">
                    {anom.shortText}
                  </text>
                </g>
              </g>
            );
          })}
          {showAnomalies && (tpo?.naked_tpocs || []).map((nt, nti) => {
            if (nt.price < pMin || nt.price > pMax) return null;
            const ny = yOf(nt.price);
            return (
              <g key={`nt-${nti}`} pointerEvents="none">
                <line x1={leftPad + chartW * 0.35} y1={ny} x2={W - rightAxisW} y2={ny} stroke="#f472b6" strokeWidth="1" strokeDasharray="2 3" opacity="0.75" />
                <text x={leftPad + chartW * 0.35 + 4} y={ny - 3} fill="#f472b6" fontSize="8.2" fontFamily="monospace" fontWeight="700">
                  nTPO POC ${nt.price}
                </text>
              </g>
            );
          })}

          {/* Crosshair Lines */}
          {hoverInfo && (
            <g pointerEvents="none">
              <line x1={hoverInfo.svgX} y1={topPad} x2={hoverInfo.svgX} y2={H - 24} stroke="rgba(125, 211, 252, 0.5)" strokeWidth="1" strokeDasharray="3 3" />
              <line x1={leftPad} y1={hoverInfo.svgY} x2={W - rightAxisW} y2={hoverInfo.svgY} stroke="rgba(125, 211, 252, 0.5)" strokeWidth="1" strokeDasharray="3 3" />
            </g>
          )}
        </svg>
      </div>
      {showAvwaps && avwapPolylines.length > 0 && (
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.45rem', fontSize: '0.69rem', fontFamily: 'monospace', color: '#cbd5e1' }}>
          {avwapAnchors.map((anc) => (
            <span
              key={anc.key}
              className="mp-tag"
              style={{ borderColor: `${anc.color}66`, color: anc.color, background: 'rgba(15,23,42,0.8)' }}
              title={`Anchored on ${anc.anchor_date}`}
            >
              {anc.label}: ${Number(anc.price || 0).toFixed(2)} ({anc.dist_pct >= 0 ? '+' : ''}{anc.dist_pct}%)
            </span>
          ))}
        </div>
      )}
    </div>
  );
}

function ApproachingAvwapBanner({ approaching, onInspect }) {
  if (!Array.isArray(approaching) || approaching.length === 0) return null;
  const isPinch = approaching.length >= 2;
  return (
    <div className="tpo-avwap-alert-banner">
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.4rem' }}>
        <span style={{ fontSize: '0.72rem', fontWeight: 900, color: '#5eead4' }}>
          📐 {isPinch ? `AVWAP PINCH CONFLUENCE (${approaching.length} LEVELS IN PLAY)` : 'APPROACHING AVWAP ALERT'}
        </span>
        <span style={{ fontSize: '0.65rem', color: '#94a3b8' }}>Click any AVWAP pill to inspect support/resistance test</span>
      </div>
      <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.38rem' }}>
        {approaching.map((av) => {
          const cls =
            av.status === 'AT_LEVEL'
              ? 'tpo-avwap-chip tpo-avwap-chip-at'
              : av.role === 'SUPPORT_TEST'
              ? 'tpo-avwap-chip tpo-avwap-chip-sup'
              : 'tpo-avwap-chip tpo-avwap-chip-res';
          return (
            <button
              key={av.key || av.label}
              type="button"
              className={cls}
              title={av.reason}
              onClick={() => onInspect?.(av)}
            >
              <span>{av.status === 'AT_LEVEL' ? '⚡' : av.role === 'SUPPORT_TEST' ? '🛡️' : '🎯'}</span>
              <span>{av.direction_label}</span>
              <span style={{ color: '#e2e8f0' }}>{av.label}</span>
              <span>${Number(av.price).toFixed(2)}</span>
              <span style={{ opacity: 0.9 }}>
                ({av.dist_pct >= 0 ? '+' : ''}{av.dist_pct}% · {av.dist_atr}x ATR)
              </span>
            </button>
          );
        })}
      </div>
    </div>
  );
}

function AnomalyReasonsPanel({
  anomalies,
  activeRowIdx,
  onSelect,
  headerSuffix = '',
  testId = 'tpo-anomaly-reasons-panel',
}) {
  if (!Array.isArray(anomalies) || anomalies.length === 0) return null;
  return (
    <div className="tpo-anomaly-strip" data-testid={testId}>
      <div style={{ fontSize: '0.7rem', fontWeight: 800, color: '#fdba74', fontFamily: 'monospace' }}>
        ⚡ MARKET PROFILE ANOMALIES — WHY EACH IS FLAGGED ({anomalies.length} Detected{headerSuffix})
      </div>
      <div className="tpo-anom-list">
        {anomalies.map((anom, ai) => {
          const isHigh = anom.severity === 'HIGH';
          const isActive = activeRowIdx != null && activeRowIdx === anom.row_idx;
          return (
            <button
              key={ai}
              type="button"
              data-testid="tpo-anom-card"
              onClick={() => onSelect?.(anom)}
              className={`tpo-anom-card ${isHigh ? 'tpo-anom-card-high' : ''} ${isActive ? 'tpo-anom-card-active' : ''}`}
            >
              <div className="tpo-anom-card-top">
                <span style={{ fontWeight: 900, color: isHigh ? '#fda4af' : '#fdba74' }}>
                  {anom.badge}
                </span>
                <span style={{ color: '#e2e8f0', fontWeight: 800 }}>
                  ${Number(anom.price).toFixed(2)} ({anom.side})
                </span>
                {anom.evidence_tag && (
                  <span className="tpo-anom-evidence">{anom.evidence_tag}</span>
                )}
                <span style={{ marginLeft: 'auto', fontSize: '0.62rem', color: '#7dd3fc', fontWeight: 700 }}>
                  Focus Row ↗
                </span>
              </div>
              <div className="tpo-anom-why">
                <strong style={{ color: '#fdba74' }}>Why anomaly:</strong> {anom.why_anomaly || anom.detail}
              </div>
              {anom.auction_implication && (
                <div className="tpo-anom-imp">
                  <strong style={{ color: '#7dd3fc' }}>Implication:</strong> {anom.auction_implication}
                </div>
              )}
            </button>
          );
        })}
      </div>
    </div>
  );
}

/* ── Expanded Latest Session Split-TPO Chart (Per-TPO POC + Per-TPO HB + Session HB + Week H/L + Anomalies + VWAP + Auction Markings) ── */
function TpoWallBoundaryBar({ side, wallMeta, spotPrice, rangeHigh, rangeLow, onInspect }) {
  if (!wallMeta) return null;
  const isCall = side === 'CALL';
  const price = isCall ? wallMeta.call_wall : wallMeta.put_wall;
  if (price == null) return null;

  const oi = isCall ? wallMeta.call_wall_oi : wallMeta.put_wall_oi;
  const gexM = isCall ? wallMeta.call_wall_gex_m : wallMeta.put_wall_gex_m;
  const tier = (isCall ? wallMeta.call_wall_tier : wallMeta.put_wall_tier) || 'MODERATE';
  const strength = isCall ? wallMeta.call_wall_strength : wallMeta.put_wall_strength;
  const thick = Number((isCall ? wallMeta.call_wall_thickness : wallMeta.put_wall_thickness) || 2);
  const rawDist = isCall ? wallMeta.call_wall_dist_pct : wallMeta.put_wall_dist_pct;
  const distPct =
    rawDist != null
      ? Number(rawDist)
      : spotPrice > 0
      ? ((Number(price) - Number(spotPrice)) / Number(spotPrice)) * 100
      : null;
  const shortReason =
    (isCall ? wallMeta.call_wall_gamma_short : wallMeta.put_wall_gamma_short) ||
    (isCall ? 'Dealer Call Resistance' : 'Dealer Put Support');
  const fullReason = isCall ? wallMeta.call_wall_gamma_reason : wallMeta.put_wall_gamma_reason;
  const inVisibleRange =
    rangeLow != null && rangeHigh != null && Number(price) >= Number(rangeLow) && Number(price) <= Number(rangeHigh);

  const tierBg =
    tier === 'EXTREME'
      ? isCall
        ? '#10b981'
        : '#f43f5e'
      : tier === 'STRONG'
      ? isCall
        ? 'rgba(16,185,129,0.28)'
        : 'rgba(244,63,94,0.28)'
      : 'rgba(148,163,184,0.18)';
  const tierCol = tier === 'EXTREME' ? '#04120c' : isCall ? '#6ee7b7' : '#fecdd3';

  return (
    <button
      type="button"
      onClick={() => onInspect?.(isCall ? 'CALL_WALL' : 'PUT_WALL')}
      className={`tpo-wall-boundary-bar ${isCall ? 'tpo-wall-boundary-call' : 'tpo-wall-boundary-put'}`}
      style={{
        borderBottom: isCall ? `${thick}px solid #10b981` : undefined,
        borderTop: !isCall ? `${thick}px solid #f43f5e` : undefined,
      }}
      title={fullReason || `Click to inspect ${isCall ? 'Call Wall' : 'Put Wall'} gamma mechanics`}
    >
      <div style={{ display: 'flex', alignItems: 'center', gap: '0.42rem', flexWrap: 'wrap' }}>
        <span style={{ fontWeight: 900 }}>
          🧱 {isCall ? 'CALL WALL (RES)' : 'PUT WALL (SUP)'} ${Number(price).toFixed(2)}
        </span>
        {distPct != null && (
          <span style={{ opacity: 0.9, fontWeight: 700 }}>
            ({distPct >= 0 ? '+' : ''}{distPct.toFixed(1)}%)
          </span>
        )}
        <span className="tpo-wall-tier-badge" style={{ background: tierBg, color: tierCol }}>
          {tier}{strength != null ? ` ${strength}/100` : ''} · {thick}px
        </span>
        <span
          className="tpo-wall-tier-badge"
          style={{
            background: inVisibleRange ? 'rgba(56,189,248,0.22)' : 'rgba(15,23,42,0.55)',
            color: inVisibleRange ? '#7dd3fc' : '#94a3b8',
            border: '1px solid rgba(148,163,184,0.25)',
          }}
        >
          {inVisibleRange ? 'IN GRID' : isCall ? 'ABOVE GRID ↑' : 'BELOW GRID ↓'}
        </span>
      </div>
      <div style={{ display: 'flex', alignItems: 'center', gap: '0.45rem', flexWrap: 'wrap' }}>
        {oi != null && (
          <span style={{ color: '#e2e8f0', fontWeight: 700 }}>
            {(Number(oi) / 1000).toFixed(1)}k OI
          </span>
        )}
        {gexM != null && (
          <span style={{ color: isCall ? '#34d399' : '#fda4af', fontWeight: 800 }}>
            GEX ${Number(gexM).toFixed(1)}M
          </span>
        )}
        <span className="tpo-wall-reason">⚡ {shortReason}</span>
      </div>
    </button>
  );
}


function MultiSessionVwapOverlay({ containerRef, multiSess }) {
  const [geom, setGeom] = useState(null);

  useLayoutEffect(() => {
    const el = containerRef?.current;
    if (!el || !multiSess?.prices?.length || !multiSess?.sessions?.length) {
      setGeom(null);
      return undefined;
    }
    const measure = () => {
      const firstRow = el.querySelector('.tpo-multi-row');
      if (!firstRow) return;
      const cols = [];
      for (let i = 0; i < multiSess.sessions.length; i += 1) {
        const cell = firstRow.children[1 + i];
        if (cell) {
          cols.push({ left: cell.offsetLeft, width: cell.offsetWidth });
        }
      }
      if (!cols.length || el.scrollHeight <= 0) return;
      setGeom({ width: el.scrollWidth, height: el.scrollHeight, cols });
    };
    measure();
    const ro = typeof ResizeObserver !== 'undefined' ? new ResizeObserver(measure) : null;
    if (ro) ro.observe(el);
    window.addEventListener('resize', measure);
    return () => {
      ro?.disconnect();
      window.removeEventListener('resize', measure);
    };
  }, [containerRef, multiSess]);

  if (!geom || !multiSess?.prices?.length) return null;

  const prices = multiSess.prices;
  const nRows = prices.length;
  const topPx = Number(prices[0]);
  const botPx = Number(prices[nRows - 1]);
  const stepPx = nRows > 1 ? Math.abs(topPx - Number(prices[1])) : 0.25;
  const rowH = geom.height / Math.max(1, nRows);
  const yOfPrice = (p) => {
    const idxF = stepPx > 0 ? (topPx - Number(p)) / stepPx : 0;
    const clamped = Math.max(-0.2, Math.min(nRows - 0.8, idxF));
    return (clamped + 0.5) * rowH;
  };

  const sessionCurves = (multiSess.sessions || [])
    .map((sess, sIdx) => {
      const col = geom.cols[sIdx];
      const ptsArr = sess.vwap_curve || [];
      if (!col || ptsArr.length < 2) return null;
      const padX = Math.min(6, col.width * 0.08);
      const innerW = Math.max(8, col.width - padX * 2);
      const pts = ptsArr.map((pt) => {
        const x = (col.left + padX + Number(pt.frac || 0) * innerW).toFixed(1);
        const y = yOfPrice(pt.price).toFixed(1);
        return `${x},${y}`;
      });
      const last = ptsArr[ptsArr.length - 1];
      return {
        sIdx,
        points: pts.join(' '),
        endX: col.left + padX + Number(last.frac || 1) * innerW,
        endY: yOfPrice(last.price),
        endPrice: last.price,
      };
    })
    .filter(Boolean);

  const wtdArr = multiSess.wtd_vwap_curve || [];
  const wtdPts = wtdArr
    .map((pt) => {
      const col = geom.cols[pt.sess_idx];
      if (!col) return null;
      const padX = Math.min(6, col.width * 0.08);
      const innerW = Math.max(8, col.width - padX * 2);
      const x = col.left + padX + Number(pt.frac || 0) * innerW;
      const y = yOfPrice(pt.price);
      return { x, y, price: pt.price };
    })
    .filter(Boolean);

  return (
    <svg
      width={geom.width}
      height={geom.height}
      viewBox={`0 0 ${geom.width} ${geom.height}`}
      className="tpo-curve-overlay"
      data-testid="multi-tpo-vwap-curves"
    >
      {sessionCurves.map((sc) => (
        <g key={`sv-${sc.sIdx}`}>
          <polyline fill="none" stroke="rgba(20, 184, 166, 0.28)" strokeWidth="4.5" strokeLinecap="round" strokeLinejoin="round" points={sc.points} />
          <polyline fill="none" stroke="#14b8a6" strokeWidth="2.1" strokeLinecap="round" strokeLinejoin="round" points={sc.points} />
          <circle cx={sc.endX} cy={sc.endY} r="3" fill="#5eead4" stroke="#042f2e" strokeWidth="1" />
        </g>
      ))}
      {wtdPts.length >= 2 && (
        <g>
          <polyline
            fill="none"
            stroke="#818cf8"
            strokeWidth="1.8"
            strokeDasharray="5 3"
            strokeLinecap="round"
            strokeLinejoin="round"
            points={wtdPts.map((p) => `${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(' ')}
          />
          <circle
            cx={wtdPts[wtdPts.length - 1].x}
            cy={wtdPts[wtdPts.length - 1].y}
            r="3"
            fill="#a5b4fc"
            stroke="#0f172a"
            strokeWidth="1"
          />
        </g>
      )}
    </svg>
  );
}

function ExpandedLatestSessionTpoChart({ tpo, onCollapse, onInspectLevel, focusedKind, focusedRowIdx }) {
  const bodyRef = useRef(null);
  const [geom, setGeom] = useState(null);
  const periods = tpo?.tpo_periods || [];
  const rows = tpo?.tpo_rows || [];

  useLayoutEffect(() => {
    const el = bodyRef.current;
    if (!el || !periods.length || !rows.length) {
      setGeom(null);
      return undefined;
    }
    const measure = () => {
      const firstRow = el.querySelector('.tpo-expanded-row');
      if (!firstRow) return;
      const centers = [];
      for (let i = 0; i < periods.length; i += 1) {
        const cell = firstRow.children[2 + i];
        if (cell) {
          centers.push(cell.offsetLeft + cell.offsetWidth / 2);
        }
      }
      if (!centers.length || el.scrollHeight <= 0) return;
      setGeom({ width: el.scrollWidth, height: el.scrollHeight, centers });
    };
    measure();
    const ro = typeof ResizeObserver !== 'undefined' ? new ResizeObserver(measure) : null;
    if (ro) ro.observe(el);
    window.addEventListener('resize', measure);
    return () => {
      ro?.disconnect();
      window.removeEventListener('resize', measure);
    };
  }, [periods, rows]);

  if (!periods.length || !rows.length) {
    return (
      <div style={{ padding: '1.25rem', color: '#94a3b8', fontFamily: 'monospace' }}>
        Split-column TPO period breakdown is unavailable for this session.
      </div>
    );
  }

  const gridCols = `96px 8px repeat(${periods.length}, minmax(56px, 1fr)) 188px`;
  const hiFinished = tpo.high_auction_status === 'FINISHED';
  const loFinished = tpo.low_auction_status === 'FINISHED';
  const pocSrcLabel =
    tpo.sub_bar_source === '1M_TRADIER'
      ? '1m Tradier Live'
      : tpo.sub_bar_source === '1M_VOL'
      ? '1m Vol'
      : tpo.sub_bar_source === '5M_VOL'
      ? '5m Vol'
      : 'OHLC Est';

  // Build SVG developing VWAP curve coordinates aligned to Period column centers & price rows
  let splitSvgOverlay = null;
  if (geom && rows.length >= 1) {
    const nRows = rows.length;
    const topPx = Number(rows[0].price);
    const stepPx = nRows > 1 ? Math.abs(topPx - Number(rows[1].price)) : Number(tpo?.tpo_tick_size || 0.25);
    const rowH = geom.height / Math.max(1, nRows);
    const yOfPrice = (p) => {
      const idxF = stepPx > 0 ? (topPx - Number(p)) / stepPx : 0;
      const clamped = Math.max(-0.2, Math.min(nRows - 0.8, idxF));
      return (clamped + 0.5) * rowH;
    };
    const svPts = [];
    const wtdPts = [];
    periods.forEach((p, i) => {
      const cx = geom.centers[i];
      if (cx === undefined) return;
      if (p.period_vwap != null && Number.isFinite(Number(p.period_vwap))) {
        svPts.push({ x: cx, y: yOfPrice(p.period_vwap), price: Number(p.period_vwap) });
      }
      if (p.period_wtd_vwap != null && Number.isFinite(Number(p.period_wtd_vwap))) {
        wtdPts.push({ x: cx, y: yOfPrice(p.period_wtd_vwap), price: Number(p.period_wtd_vwap) });
      }
    });
    if (svPts.length >= 2 || wtdPts.length >= 2) {
      const lastSv = svPts[svPts.length - 1];
      const lastWtd = wtdPts[wtdPts.length - 1];
      splitSvgOverlay = (
        <svg
          width={geom.width}
          height={geom.height}
          viewBox={`0 0 ${geom.width} ${geom.height}`}
          className="tpo-curve-overlay"
          data-testid="split-tpo-vwap-curves"
        >
          {svPts.length >= 2 && (
            <g>
              <polyline
                fill="none"
                stroke="rgba(20, 184, 166, 0.28)"
                strokeWidth="5"
                strokeLinecap="round"
                strokeLinejoin="round"
                points={svPts.map((p) => `${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(' ')}
              />
              <polyline
                fill="none"
                stroke="#14b8a6"
                strokeWidth="2.3"
                strokeLinecap="round"
                strokeLinejoin="round"
                points={svPts.map((p) => `${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(' ')}
              />
              {svPts.map((pt, idx) => (
                <circle key={`svp-${idx}`} cx={pt.x} cy={pt.y} r="2.6" fill="#5eead4" stroke="#042f2e" strokeWidth="0.9" />
              ))}
              {lastSv && (
                <text x={lastSv.x + 6} y={Math.max(12, lastSv.y - 4)} fill="#5eead4" fontSize="9" fontFamily="monospace" fontWeight="900">
                  S-VWAP ${lastSv.price.toFixed(2)}
                </text>
              )}
            </g>
          )}
          {wtdPts.length >= 2 && (
            <g>
              <polyline
                fill="none"
                stroke="#818cf8"
                strokeWidth="1.8"
                strokeDasharray="5 3"
                strokeLinecap="round"
                strokeLinejoin="round"
                points={wtdPts.map((p) => `${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(' ')}
              />
              <circle cx={lastWtd.x} cy={lastWtd.y} r="2.6" fill="#a5b4fc" stroke="#0f172a" strokeWidth="0.9" />
              {lastWtd && (
                <text x={lastWtd.x + 6} y={Math.min(geom.height - 6, lastWtd.y + 11)} fill="#a5b4fc" fontSize="8.5" fontFamily="monospace" fontWeight="800">
                  WTD ${lastWtd.price.toFixed(2)}
                </text>
              )}
            </g>
          )}
        </svg>
      );
    }
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '0.6rem', minWidth: 0 }}>
      {/* Structure & Auction Reference Ribbon */}
      <div className="tpo-expanded-ribbon">
        {tpo.live_price != null && (() => {
          const lpSess = tpo.live_price_session || (tpo.is_live_session ? 'LIVE_RTH' : 'LAST_CLOSE');
          const lpTag = lpSess === 'LIVE_RTH' ? 'LIVE' : lpSess === 'PREMARKET' ? 'PREMKT' : lpSess === 'AFTERHOURS' ? 'AH' : 'LAST';
          const lpPos = (tpo.live_change_pct ?? 0) >= 0;
          return (
            <button
              type="button"
              data-testid="tpo-live-price-pill"
              className="tpo-marker-chip tpo-btn-chip tpo-live-pill-chip"
              onClick={() => onInspectLevel?.('LIVE_PRICE')}
              style={{
                background: lpPos ? 'rgba(16,185,129,0.2)' : 'rgba(244,63,94,0.2)',
                color: lpPos ? '#34d399' : '#fda4af',
                border: `1px solid ${lpPos ? 'rgba(16,185,129,0.55)' : 'rgba(244,63,94,0.55)'}`,
              }}
              title="Click to jump to live price level and inspect position vs current TPO, VA, POC & IB"
            >
              <span>● {lpTag} ${Number(tpo.live_price).toFixed(2)}</span>
              {tpo.live_change_pct != null && (
                <span>({tpo.live_change_pct >= 0 ? '+' : ''}{Number(tpo.live_change_pct).toFixed(2)}%)</span>
              )}
              {tpo.current_tpo_letter && <span>· TPO {tpo.current_tpo_letter}</span>}
            </button>
          );
        })()}
        <button
          type="button"
          className={hiFinished ? 'tpo-auction-badge-fin' : 'tpo-auction-badge-unfin'}
          title={tpo.high_auction_reason ? `${tpo.high_auction_reason} — Click to inspect High Auction` : 'Click to inspect High Auction'}
          onClick={() => onInspectLevel?.('HIGH')}
        >
          {hiFinished ? '✓ FINISHED HIGH' : '⚠ UNFINISHED HIGH'}
        </button>
        {tpo.poor_high && (
          <button
            type="button"
            className="tpo-marker-chip tpo-btn-chip"
            onClick={() => onInspectLevel?.('HIGH')}
            style={{ background: 'rgba(244,63,94,0.2)', color: '#fda4af', border: '1px solid rgba(244,63,94,0.5)' }}
          >
            POOR HI
          </button>
        )}
        {tpo.weak_high && (
          <button
            type="button"
            className="tpo-marker-chip tpo-btn-chip"
            title={tpo.weak_high_ref || ''}
            onClick={() => onInspectLevel?.('HIGH')}
            style={{ background: 'rgba(251,146,60,0.2)', color: '#fdba74', border: '1px solid rgba(251,146,60,0.5)' }}
          >
            WEAK HI ({tpo.weak_high_ref})
          </button>
        )}

        <button
          type="button"
          className={loFinished ? 'tpo-auction-badge-fin' : 'tpo-auction-badge-unfin'}
          title={tpo.low_auction_reason ? `${tpo.low_auction_reason} — Click to inspect Low Auction` : 'Click to inspect Low Auction'}
          onClick={() => onInspectLevel?.('LOW')}
        >
          {loFinished ? '✓ FINISHED LOW' : '⚠ UNFINISHED LOW'}
        </button>
        {tpo.poor_low && (
          <button
            type="button"
            className="tpo-marker-chip tpo-btn-chip"
            onClick={() => onInspectLevel?.('LOW')}
            style={{ background: 'rgba(244,63,94,0.2)', color: '#fda4af', border: '1px solid rgba(244,63,94,0.5)' }}
          >
            POOR LO
          </button>
        )}
        {tpo.weak_low && (
          <button
            type="button"
            className="tpo-marker-chip tpo-btn-chip"
            title={tpo.weak_low_ref || ''}
            onClick={() => onInspectLevel?.('LOW')}
            style={{ background: 'rgba(251,146,60,0.2)', color: '#fdba74', border: '1px solid rgba(251,146,60,0.5)' }}
          >
            WEAK LO ({tpo.weak_low_ref})
          </button>
        )}

        {tpo.session_halfback != null && (
          <button
            type="button"
            className="tpo-marker-chip tpo-btn-chip"
            onClick={() => onInspectLevel?.('HALFBACK')}
            style={{ background: 'rgba(217,70,239,0.16)', color: '#f0abfc', border: '1px solid rgba(217,70,239,0.45)' }}
          >
            ┄ S-HB ${Number(tpo.session_halfback).toFixed(2)}
          </button>
        )}
        {tpo.session_vwap != null && (
          <button
            type="button"
            className="tpo-marker-chip tpo-btn-chip"
            onClick={() => onInspectLevel?.('VWAP')}
            style={{ background: 'rgba(20,184,166,0.18)', color: '#5eead4', border: '1px solid rgba(20,184,166,0.45)' }}
          >
            S-VWAP ${Number(tpo.session_vwap).toFixed(2)}
          </button>
        )}
        {tpo.wtd_avwap != null && (
          <button
            type="button"
            className="tpo-marker-chip tpo-btn-chip"
            onClick={() => onInspectLevel?.('WTD_AVWAP')}
            style={{ background: 'rgba(129,140,248,0.18)', color: '#a5b4fc', border: '1px solid rgba(129,140,248,0.45)' }}
          >
            WTD AVWAP ${Number(tpo.wtd_avwap).toFixed(2)}
          </button>
        )}
        {tpo.call_wall != null && (
          <button
            type="button"
            className="tpo-marker-chip tpo-btn-chip"
            onClick={() => onInspectLevel?.('CALL_WALL')}
            style={{ background: 'rgba(16,185,129,0.16)', color: '#34d399', border: '1px solid rgba(16,185,129,0.5)' }}
          >
            🧱 CW ${Number(tpo.call_wall).toFixed(2)}
          </button>
        )}
        {tpo.put_wall != null && (
          <button
            type="button"
            className="tpo-marker-chip tpo-btn-chip"
            onClick={() => onInspectLevel?.('PUT_WALL')}
            style={{ background: 'rgba(244,63,94,0.16)', color: '#fda4af', border: '1px solid rgba(244,63,94,0.5)' }}
          >
            🧱 PW ${Number(tpo.put_wall).toFixed(2)}
          </button>
        )}
        {tpo.max_pain_in_range != null && (
          <button
            type="button"
            className="tpo-marker-chip tpo-btn-chip"
            onClick={() => onInspectLevel?.('MAX_PAIN')}
            style={{ background: 'rgba(244,114,182,0.18)', color: '#f9a8d4', border: '1px solid rgba(244,114,182,0.45)' }}
          >
            MAX PAIN ${Number(tpo.max_pain_in_range).toFixed(2)}
          </button>
        )}
        {(tpo.anomaly_count || 0) > 0 && (
          <button
            type="button"
            className="tpo-marker-chip tpo-btn-chip"
            onClick={() => onInspectLevel?.('ANOMALY', tpo.anomalies?.[0])}
            style={{ background: 'rgba(251,146,60,0.18)', color: '#fdba74', border: '1px solid rgba(251,146,60,0.45)' }}
          >
            ⚡ {tpo.anomaly_count} Anomalies
          </button>
        )}
        {tpo.week_high != null && tpo.week_low != null && (
          <button
            type="button"
            className="tpo-marker-chip tpo-btn-chip"
            onClick={() => onInspectLevel?.('WEEK_HIGH')}
            title={tpo.prev_week_high ? `Prev Week: $${tpo.prev_week_low} – $${tpo.prev_week_high}` : 'Click to highlight Weekly High/Low'}
            style={{ background: 'rgba(56,189,248,0.14)', color: '#7dd3fc', border: '1px solid rgba(56,189,248,0.4)' }}
          >
            WK H/L ${Number(tpo.week_high).toFixed(2)} / ${Number(tpo.week_low).toFixed(2)}
          </button>
        )}
        <span className="tpo-marker-chip" style={{ background: 'rgba(245,158,11,0.14)', color: '#fde68a', border: '1px solid rgba(245,158,11,0.4)' }}>
          Per-TPO POC ({pocSrcLabel})
        </span>
        {tpo.tpo_tick_size != null && (
          <span
            className="tpo-marker-chip"
            style={{ background: 'rgba(148,163,184,0.14)', color: '#cbd5e1', border: '1px solid rgba(148,163,184,0.35)' }}
            title={`Adaptive ATR + Price-Tier TPO step: ${tpo.tpo_tick_basis || 'Auto ATR'}`}
          >
            📏 Tick ${Number(tpo.tpo_tick_size).toFixed(2)} ({tpo.tpo_tick_basis || 'Auto ATR'})
          </span>
        )}

        {onCollapse && (
          <button
            type="button"
            className="mp-pill"
            onClick={onCollapse}
            style={{ marginLeft: 'auto', fontSize: '0.67rem', padding: '0.18rem 0.5rem' }}
          >
            🗓️ Collapse to 5D
          </button>
        )}
      </div>

      {/* Scrollable Split-Column Chart Grid */}
      <div className="tpo-expanded-scroll">
        <div className="tpo-expanded-header" style={{ gridTemplateColumns: gridCols }}>
          <div className="tpo-expanded-sticky-price" style={{ color: tpo.is_live_session ? '#34d399' : '#64748b' }}>
            PRICE ({tpo.date?.slice(5)}{tpo.is_live_session ? ' LIVE' : ''})
          </div>
          <div />
          {periods.map((p) => (
            <div key={p.letter} className={`tpo-expanded-period-hdr ${p.is_current_period ? 'tpo-period-hdr-current' : ''}`}>
              <div style={{ display: 'flex', alignItems: 'center', gap: '4px' }}>
                <span style={{ color: TPO_LETTER_COLORS[p.letter] || '#cbd5e1', fontWeight: 900, fontSize: '0.78rem' }}>
                  {p.letter}
                </span>
                {p.is_current_period && (
                  <span
                    className="tpo-period-cur-tag"
                    title={tpo.is_live_session ? 'Developing live 30m TPO period right now' : 'Latest completed 30m TPO period'}
                  >
                    {tpo.is_live_session ? 'NOW' : 'CUR'}
                  </span>
                )}
                {p.otf_step && p.otf_step !== 'OPEN' && (
                  <span
                    title={`Period ${p.letter}: ${p.otf_step.replace('_', ' ')} (RF ${p.rf_delta >= 0 ? '+' : ''}${p.rf_delta ?? 0})`}
                    style={{
                      fontSize: '0.58rem',
                      fontWeight: 900,
                      color: p.otf_step === 'OTF_UP' ? '#34d399' : p.otf_step === 'OTF_DOWN' ? '#fda4af' : '#94a3b8',
                    }}
                  >
                    {p.otf_step === 'OTF_UP' ? '▲' : p.otf_step === 'OTF_DOWN' ? '▼' : '↔'}
                  </span>
                )}
                <span style={{ color: '#64748b', fontSize: '0.58rem' }}>{p.time_label}</span>
              </div>
              <div style={{ color: '#fbbf24', fontSize: '0.58rem', fontWeight: 800 }}>P:${Number(p.poc).toFixed(2)}</div>
              <div style={{ color: '#22d3ee', fontSize: '0.58rem', fontWeight: 700 }}>½:${Number(p.half_back).toFixed(2)}</div>
              {p.period_vwap != null && (
                <div style={{ color: '#5eead4', fontSize: '0.56rem', fontWeight: 700 }}>V:${Number(p.period_vwap).toFixed(2)}</div>
              )}
            </div>
          ))}
          <div style={{ color: '#94a3b8', fontWeight: 800, paddingLeft: '6px', display: 'flex', alignItems: 'center' }}>
            AUCTION / LEVELS
          </div>
        </div>

        <div ref={bodyRef} style={{ position: 'relative', minWidth: 'max-content' }}>
        {splitSvgOverlay}
        {tpo.live_price != null && tpo.live_price_position === 'ABOVE_RANGE' && (
          <div className="tpo-live-out-banner tpo-live-out-above" data-testid="tpo-live-price-banner">
            ▲ {tpo.live_price_session === 'PREMARKET' ? 'PREMARKET' : tpo.live_price_session === 'AFTERHOURS' ? 'AFTER-HOURS' : 'LIVE'} PRICE ${Number(tpo.live_price).toFixed(2)}
            {tpo.live_change_pct != null ? ` (${tpo.live_change_pct >= 0 ? '+' : ''}${Number(tpo.live_change_pct).toFixed(2)}%)` : ''} — ABOVE LATEST RTH TPO RANGE ({tpo.current_tpo_letter ? `Latest TPO ${tpo.current_tpo_letter} High $${Number(tpo.high).toFixed(2)}` : `High $${Number(tpo.high).toFixed(2)}`})
          </div>
        )}
        {rows.map((row, rIdx) => {
          const isFocused =
            (focusedRowIdx != null && focusedRowIdx === rIdx) ||
            (focusedKind === 'LIVE_PRICE' && row.is_live_price) ||
            (focusedKind === 'HIGH' && row.is_session_high) ||
            (focusedKind === 'LOW' && row.is_session_low) ||
            (focusedKind === 'HALFBACK' && row.is_halfback) ||
            (focusedKind === 'VWAP' && row.is_session_vwap) ||
            (focusedKind === 'WTD_AVWAP' && row.is_wtd_avwap) ||
            (focusedKind === 'MAX_PAIN' && row.is_max_pain) ||
            (focusedKind === 'CALL_WALL' && row.is_call_wall) ||
            (focusedKind === 'PUT_WALL' && row.is_put_wall) ||
            (focusedKind === 'WEEK_HIGH' && row.is_week_high) ||
            (focusedKind === 'WEEK_LOW' && row.is_week_low);
          const rowTag = row.is_live_price
            ? 'LIVE_PRICE'
            : row.is_session_high
            ? 'HIGH'
            : row.is_session_low
            ? 'LOW'
            : row.is_halfback
            ? 'HALFBACK'
            : row.is_session_vwap
            ? 'VWAP'
            : row.is_wtd_avwap
            ? 'WTD_AVWAP'
            : row.is_max_pain
            ? 'MAX_PAIN'
            : row.is_call_wall
            ? 'CALL_WALL'
            : row.is_put_wall
            ? 'PUT_WALL'
            : row.is_week_high
            ? 'WEEK_HIGH'
            : row.is_week_low
            ? 'WEEK_LOW'
            : undefined;
          const rowCls = [
            'tpo-expanded-row',
            row.is_live_price ? 'tpo-row-live-price' : '',
            row.in_va ? 'tpo-row-va' : '',
            row.is_poc ? 'tpo-row-poc' : '',
            row.is_halfback ? 'tpo-row-halfback' : '',
            row.is_session_vwap ? 'tpo-row-vwap' : '',
            row.is_wtd_avwap ? 'tpo-row-wtd' : '',
            row.is_call_wall ? 'tpo-row-call-wall' : '',
            row.is_put_wall ? 'tpo-row-put-wall' : '',
            row.is_single_print ? 'tpo-row-sp' : '',
            row.is_anomaly ? 'tpo-row-anomaly' : '',
            row.is_week_high ? 'tpo-row-wk-hi' : '',
            row.is_week_low ? 'tpo-row-wk-lo' : '',
            isFocused ? 'tpo-row-focused' : '',
          ]
            .filter(Boolean)
            .join(' ');

          return (
            <div key={rIdx} className={rowCls} data-tpo-row={rowTag} data-tpo-idx={rIdx} style={{ gridTemplateColumns: gridCols }}>
              <div className="tpo-expanded-sticky-price">
                {row.is_live_price && (
                  <span className="tpo-live-badge" data-testid="tpo-row-live-tag" title={`Live Price $${Number(tpo.live_price).toFixed(2)}`}>
                    ◀ LIVE
                  </span>
                )}
                {row.is_anomaly && <span style={{ color: '#fb923c', fontSize: '0.58rem' }} title={row.anomaly_detail || 'Market Profile Anomaly'}>⚡</span>}
                {row.is_session_vwap && <span style={{ color: '#5eead4', fontSize: '0.58rem' }} title="Session VWAP">~</span>}
                {(row.is_call_wall || row.is_put_wall) && <span style={{ fontSize: '0.56rem' }}>🧱</span>}
                {row.is_poc && <span style={{ color: '#fbbf24', fontSize: '0.58rem' }}>★</span>}
                {row.is_halfback && <span style={{ color: '#e879f9', fontSize: '0.58rem' }}>½</span>}
                <span>${Number(row.price).toFixed(2)}</span>
              </div>
              <div
                style={{
                  width: '4px',
                  height: '16px',
                  borderRadius: '2px',
                  margin: '0 auto',
                  background: row.is_ib ? '#38bdf8' : 'transparent',
                }}
                title={row.is_ib ? 'Initial Balance (Periods A+B)' : ''}
              />

              {periods.map((p) => {
                const inPeriod = Array.isArray(p.row_indices) && p.row_indices.includes(rIdx);
                const isPeriodPoc = p.poc_row_idx === rIdx;
                const isPeriodHb = p.hb_row_idx === rIdx;
                const isPeriodVwap = p.vwap_row_idx === rIdx;
                if (!inPeriod && !isPeriodPoc && !isPeriodHb && !isPeriodVwap) {
                  return <div key={p.letter} className="tpo-cell-period" />;
                }
                const cellCls = [
                  'tpo-cell-period',
                  row.is_live_price && p.is_current_period ? 'tpo-cell-live-now' : '',
                  isPeriodPoc && isPeriodHb
                    ? 'tpo-cell-period-both'
                    : isPeriodPoc
                    ? 'tpo-cell-period-poc'
                    : isPeriodHb
                    ? 'tpo-cell-period-hb'
                    : '',
                  isPeriodVwap ? 'tpo-cell-period-vwap' : '',
                ]
                  .filter(Boolean)
                  .join(' ');

                const tooltip = `Period ${p.letter} (${p.time_label}) | O:$${p.open} H:$${p.high} L:$${p.low} C:$${p.close} | Per-TPO POC:$${p.poc} (${p.poc_source}) | Per-TPO ½:$${p.half_back} | Period VWAP:$${p.period_vwap ?? '-'} | Session ½:$${tpo.session_halfback}`;

                return (
                  <div key={p.letter} className={cellCls} title={tooltip}>
                    <span style={{ color: TPO_LETTER_COLORS[p.letter] || '#cbd5e1', fontWeight: 900, fontSize: '0.72rem' }}>
                      {inPeriod ? p.letter : '·'}
                    </span>
                    {isPeriodPoc && isPeriodHb ? (
                      <span className="tpo-mini-tag" style={{ background: '#fbbf24', color: '#090d16' }}>
                        P·½
                      </span>
                    ) : isPeriodPoc ? (
                      <span className="tpo-mini-tag" style={{ background: 'rgba(245,158,11,0.9)', color: '#090d16' }}>
                        POC
                      </span>
                    ) : isPeriodHb ? (
                      <span className="tpo-mini-tag" style={{ background: 'rgba(34,211,238,0.85)', color: '#090d16' }}>
                        ½
                      </span>
                    ) : null}
                    {isPeriodVwap && (
                      <span className="tpo-mini-tag" style={{ background: 'rgba(20,184,166,0.9)', color: '#042f2e' }}>
                        V
                      </span>
                    )}
                  </div>
                );
              })}

              {/* Chart Markings Column: Live Price, Finished/Unfinished, Poor/Weak High/Low, Session HB, Week High/Low */}
              <div style={{ display: 'flex', alignItems: 'center', gap: '4px', flexWrap: 'wrap', paddingLeft: '6px' }}>
                {row.is_live_price && tpo.live_price != null && (
                  <button
                    type="button"
                    onClick={() => onInspectLevel?.('LIVE_PRICE')}
                    className="tpo-marker-chip tpo-btn-chip"
                    style={{ background: 'rgba(16,185,129,0.22)', color: '#34d399', border: '1px solid rgba(16,185,129,0.5)' }}
                  >
                    ● LIVE ${Number(tpo.live_price).toFixed(2)}{tpo.current_tpo_letter ? ` (${tpo.current_tpo_letter})` : ''}
                  </button>
                )}
                {row.is_session_high && (
                  <button
                    type="button"
                    className={hiFinished ? 'tpo-auction-badge-fin' : 'tpo-auction-badge-unfin'}
                    title={tpo.high_auction_reason || ''}
                    onClick={() => onInspectLevel?.('HIGH')}
                  >
                    {hiFinished ? '✓ FIN HI' : '⚠ UNFIN HI'}
                  </button>
                )}
                {row.is_poor_high && (
                  <button
                    type="button"
                    onClick={() => onInspectLevel?.('HIGH')}
                    className="tpo-marker-chip tpo-btn-chip"
                    style={{ background: 'rgba(244,63,94,0.22)', color: '#fda4af' }}
                  >
                    POOR
                  </button>
                )}
                {row.is_weak_high && (
                  <button
                    type="button"
                    onClick={() => onInspectLevel?.('HIGH')}
                    className="tpo-marker-chip tpo-btn-chip"
                    style={{ background: 'rgba(251,146,60,0.22)', color: '#fdba74' }}
                  >
                    WEAK
                  </button>
                )}

                {row.is_session_low && (
                  <button
                    type="button"
                    className={loFinished ? 'tpo-auction-badge-fin' : 'tpo-auction-badge-unfin'}
                    title={tpo.low_auction_reason || ''}
                    onClick={() => onInspectLevel?.('LOW')}
                  >
                    {loFinished ? '✓ FIN LO' : '⚠ UNFIN LO'}
                  </button>
                )}
                {row.is_poor_low && (
                  <button
                    type="button"
                    onClick={() => onInspectLevel?.('LOW')}
                    className="tpo-marker-chip tpo-btn-chip"
                    style={{ background: 'rgba(244,63,94,0.22)', color: '#fda4af' }}
                  >
                    POOR
                  </button>
                )}
                {row.is_weak_low && (
                  <button
                    type="button"
                    onClick={() => onInspectLevel?.('LOW')}
                    className="tpo-marker-chip tpo-btn-chip"
                    style={{ background: 'rgba(251,146,60,0.22)', color: '#fdba74' }}
                  >
                    WEAK
                  </button>
                )}

                {row.is_halfback && (
                  <button
                    type="button"
                    onClick={() => onInspectLevel?.('HALFBACK')}
                    className="tpo-marker-chip tpo-btn-chip"
                    style={{ background: 'rgba(217,70,239,0.2)', color: '#f0abfc' }}
                  >
                    S-HB ${Number(tpo.session_halfback).toFixed(2)}
                  </button>
                )}
                {row.is_poc && (
                  <span className="tpo-marker-chip" style={{ background: 'rgba(245,158,11,0.22)', color: '#fbbf24' }}>
                    S-POC
                  </span>
                )}
                {row.is_week_high && (
                  <button
                    type="button"
                    onClick={() => onInspectLevel?.('WEEK_HIGH')}
                    className="tpo-marker-chip tpo-btn-chip"
                    style={{ background: 'rgba(56,189,248,0.2)', color: '#7dd3fc' }}
                  >
                    WK HI
                  </button>
                )}
                {row.is_week_low && (
                  <button
                    type="button"
                    onClick={() => onInspectLevel?.('WEEK_LOW')}
                    className="tpo-marker-chip tpo-btn-chip"
                    style={{ background: 'rgba(56,189,248,0.2)', color: '#7dd3fc' }}
                  >
                    WK LO
                  </button>
                )}
                {row.is_single_print && !row.is_session_high && !row.is_session_low && (
                  <button
                    type="button"
                    onClick={() =>
                      onInspectLevel?.(
                        'ANOMALY',
                        (tpo.anomalies || []).find((a) => a.row_idx === rIdx) ||
                          (tpo.anomalies || []).find((a) => a.type === 'SINGLE_PRINT') || {
                            type: 'SINGLE_PRINT',
                            badge: '⚡ 1-PRINT',
                            price: row.price,
                            row_idx: rIdx,
                            evidence_tag: row.anomaly_evidence || `1 TPO (${row.letters || '1P'})`,
                            why_anomaly:
                              row.anomaly_why ||
                              `Only 1 TPO period (${row.letters || '1P'}) traded at $${row.price} separating two multi-TPO distributions — unfilled liquidity vacuum with zero two-way acceptance.`,
                            auction_implication: row.anomaly_implication || 'Unfilled single-print liquidity pocket — acts as S/R while held.',
                            detail: `Directional 1-TPO impulse print at $${row.price}.`,
                          }
                      )
                    }
                    className="tpo-marker-chip tpo-btn-chip"
                    style={{ background: 'rgba(251,191,36,0.16)', color: '#fde68a' }}
                  >
                    SP
                  </button>
                )}
                {row.is_anomaly && (
                  <button
                    type="button"
                    onClick={() =>
                      onInspectLevel?.(
                        'ANOMALY',
                        (tpo.anomalies || []).find((a) => a.row_idx === rIdx) || {
                          type: row.anomaly_tag === 'LEDGE' ? 'LEDGE_ANOMALY' : 'TPO_ANOMALY',
                          badge: row.anomaly_badge || (row.anomaly_tag === 'LEDGE' ? '▬ LEDGE' : '⚡ PINCH'),
                          price: row.price,
                          row_idx: rIdx,
                          evidence_tag: row.anomaly_evidence || null,
                          why_anomaly: row.anomaly_why || row.anomaly_detail || `Structural ${row.anomaly_tag || 'TPO'} anomaly at $${row.price}.`,
                          auction_implication: row.anomaly_implication || null,
                          detail: row.anomaly_detail || `Structural ${row.anomaly_tag || 'TPO'} anomaly at $${row.price}.`,
                        }
                      )
                    }
                    className="tpo-marker-chip tpo-btn-chip"
                    style={{ background: 'rgba(251,146,60,0.22)', color: '#fdba74', borderColor: 'rgba(251,146,60,0.5)' }}
                    title={row.anomaly_why || row.anomaly_detail || ''}
                  >
                    ⚡ {row.anomaly_tag || 'ANOM'}
                  </button>
                )}
                {row.is_call_wall && (
                  <button
                    type="button"
                    onClick={() => onInspectLevel?.('CALL_WALL')}
                    className="tpo-marker-chip tpo-btn-chip"
                    style={{ background: 'rgba(16,185,129,0.22)', color: '#34d399', borderColor: 'rgba(16,185,129,0.5)' }}
                  >
                    🧱 CW
                  </button>
                )}
                {row.is_put_wall && (
                  <button
                    type="button"
                    onClick={() => onInspectLevel?.('PUT_WALL')}
                    className="tpo-marker-chip tpo-btn-chip"
                    style={{ background: 'rgba(244,63,94,0.22)', color: '#fda4af', borderColor: 'rgba(244,63,94,0.5)' }}
                  >
                    🧱 PW
                  </button>
                )}
                {row.is_session_vwap && (
                  <button
                    type="button"
                    onClick={() => onInspectLevel?.('VWAP')}
                    className="tpo-marker-chip tpo-btn-chip"
                    style={{ background: 'rgba(20,184,166,0.22)', color: '#5eead4' }}
                  >
                    VWAP
                  </button>
                )}
                {row.is_wtd_avwap && (
                  <button
                    type="button"
                    onClick={() => onInspectLevel?.('WTD_AVWAP')}
                    className="tpo-marker-chip tpo-btn-chip"
                    style={{ background: 'rgba(129,140,248,0.22)', color: '#a5b4fc' }}
                  >
                    WTD
                  </button>
                )}
                {row.is_max_pain && (
                  <button
                    type="button"
                    onClick={() => onInspectLevel?.('MAX_PAIN')}
                    className="tpo-marker-chip tpo-btn-chip"
                    style={{ background: 'rgba(244,114,182,0.22)', color: '#f9a8d4' }}
                  >
                    MP
                  </button>
                )}
                {(row.avwap_tags || []).map((avt) => (
                  <button
                    key={avt.key || avt.label}
                    type="button"
                    onClick={() => onInspectLevel?.('AVWAP_ANCHOR', avt)}
                    className="tpo-marker-chip tpo-btn-chip"
                    style={{
                      background: avt.approaching_status ? 'rgba(45,212,191,0.24)' : 'rgba(56,189,248,0.16)',
                      color: avt.color || '#5eead4',
                      borderColor: avt.approaching_status ? 'rgba(45,212,191,0.65)' : undefined,
                    }}
                    title={avt.reason || `${avt.label} $${avt.price}`}
                  >
                    {avt.approaching_status ? '⚡' : '📐'}{' '}
                    {(avt.label || '').replace('63D ', '').replace(' Anchor', '').replace(' Bar', '')}
                  </button>
                ))}
              </div>
            </div>
          );
        })}
        {tpo.live_price != null && tpo.live_price_position === 'BELOW_RANGE' && (
          <div className="tpo-live-out-banner tpo-live-out-below" data-testid="tpo-live-price-banner">
            ▼ {tpo.live_price_session === 'PREMARKET' ? 'PREMARKET' : tpo.live_price_session === 'AFTERHOURS' ? 'AFTER-HOURS' : 'LIVE'} PRICE ${Number(tpo.live_price).toFixed(2)}
            {tpo.live_change_pct != null ? ` (${tpo.live_change_pct >= 0 ? '+' : ''}${Number(tpo.live_change_pct).toFixed(2)}%)` : ''} — BELOW LATEST RTH TPO RANGE ({tpo.current_tpo_letter ? `Latest TPO ${tpo.current_tpo_letter} Low $${Number(tpo.low).toFixed(2)}` : `Low $${Number(tpo.low).toFixed(2)}`})
          </div>
        )}
        </div>
      </div>

      {/* Compact Legend */}
      <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.7rem', fontSize: '0.67rem', color: '#94a3b8', fontFamily: 'monospace' }}>
        <span><strong style={{ color: '#fbbf24' }}>[POC]</strong> Per-TPO POC ({pocSrcLabel})</span>
        <span><strong style={{ color: '#22d3ee' }}>[½]</strong> Per-TPO Half-Back</span>
        <span><strong style={{ color: '#e879f9' }}>┄ S-HB</strong> Session Half-Back</span>
        <span><strong style={{ color: '#5eead4' }}>〜 S-VWAP Curve</strong> &amp; <strong style={{ color: '#a5b4fc' }}>╌ WTD AVWAP Curve</strong> Developing VWAP</span>
        <span><strong style={{ color: '#fdba74' }}>⚡ PINCH/LEDGE</strong> On-Chart Anomaly</span>
        <span><strong style={{ color: '#34d399' }}>🧱 CW</strong> / <strong style={{ color: '#fda4af' }}>PW</strong> Option Walls</span>
        <span><strong style={{ color: '#7dd3fc' }}>WK HI / WK LO</strong> Weekly Extremes</span>
        <span><strong style={{ color: '#34d399' }}>✓ FIN</strong> Finished Auction</span>
        <span><strong style={{ color: '#fda4af' }}>⚠ UNFIN / POOR / WEAK</strong> Unfinished</span>
      </div>
    </div>
  );
}

export default function MarketProfileScreener({
  onInspectDeepChart,
  onInspectFootprint,
  initialTicker,
  onClearInitialTicker,
}) {
  const [stocks, setStocks] = useState([]);
  const [posture, setPosture] = useState(null);
  const [liveMode, setLiveMode] = useState(null);
  const [lastUpdated, setLastUpdated] = useState(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);

  const [playbookFilter, setPlaybookFilter] = useState('ALL');
  const [shapeFilter, setShapeFilter] = useState('ALL');
  const [openTypeFilter, setOpenTypeFilter] = useState('ALL');
  const [minDailyVol, setMinDailyVol] = useState(2000000);
  const [sortBy, setSortBy] = useState('amt_score');
  const [searchQuery, setSearchQuery] = useState('');
  const [lookupInput, setLookupInput] = useState('');
  const [liveAutoRefresh, setLiveAutoRefresh] = useState(true);
  const [countdownSec, setCountdownSec] = useState(45);
  const [flashMap, setFlashMap] = useState({});
  const [showInfoGuide, setShowInfoGuide] = useState(false);
  const prevStocksRef = useRef({});
  const multiBodyRef = useRef(null);
  const detailReqIdRef = useRef(0);

  // Modal Deep AMT Workbench state
  const [activeTicker, setActiveTicker] = useState(null);
  const [detailData, setDetailData] = useState(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [detailView, setDetailView] = useState('COMPOSITE_VP'); // COMPOSITE_VP | TPO_30M
  const [tpoSubView, setTpoSubView] = useState('MULTI_5D'); // MULTI_5D | LATEST_SESSION | EXPANDED_LATEST
  const [vpHorizon, setVpHorizon] = useState('63D'); // 21D | 63D | YTD | 252D
  const [auctionCallout, setAuctionCallout] = useState(null);
  const [tpoTickMult, setTpoTickMult] = useState(1.0);
  const [tickScaling, setTickScaling] = useState(false);
  const [controlSyncing, setControlSyncing] = useState(false);
  const [isFullChart, setIsFullChart] = useState(false);

  const closeModal = () => {
    setActiveTicker(null);
    setIsFullChart(false);
  };

  useEffect(() => {
    if (!activeTicker) return;
    const onKeyDown = (e) => {
      if (e.key === 'Escape') {
        if (isFullChart) setIsFullChart(false);
        else setActiveTicker(null);
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [activeTicker, isFullChart]);

  const fetchScreener = async (forceRefresh = false, silent = false) => {
    if (!silent) {
      if (forceRefresh) setRefreshing(true);
      else setLoading(true);
    }
    try {
      const res = await fetch(`/api/market_profile/summary${forceRefresh ? '?refresh=true' : ''}`);
      if (res.ok) {
        const data = await res.json();
        const incoming = data.stocks || [];
        const prevMap = prevStocksRef.current || {};
        const nextFlashes = {};
        if (Object.keys(prevMap).length > 0) {
          incoming.forEach((s) => {
            const p = prevMap[s.ticker];
            if (!p) return;
            if (p.price !== s.price || p.amt_score !== s.amt_score) {
              nextFlashes[s.ticker] = Number(s.price || 0) >= Number(p.price || 0) ? 'up' : 'dn';
            }
          });
        }
        const newPrev = {};
        incoming.forEach((s) => {
          newPrev[s.ticker] = { price: s.price, amt_score: s.amt_score };
        });
        prevStocksRef.current = newPrev;

        setStocks(incoming);
        setPosture(data.posture || null);
        setLiveMode(data.live_mode || null);
        setLastUpdated(data.last_updated || null);
        if (Object.keys(nextFlashes).length > 0) {
          setFlashMap(nextFlashes);
          setTimeout(() => setFlashMap({}), 1800);
        }
      }
    } catch (err) {
      console.error('Failed loading Market Profile screener:', err);
    } finally {
      if (!silent) {
        setLoading(false);
        setRefreshing(false);
      }
    }
  };

  useEffect(() => {
    fetchScreener(false, false);
  }, []);

  const refreshDetailSilent = async (sym, tickMult, forceLive = true) => {
    if (!sym) return;
    const reqId = ++detailReqIdRef.current;
    setControlSyncing(true);
    try {
      const res = await fetch(
        `/api/market_profile/stock_analysis?ticker=${encodeURIComponent(sym)}&tick_mult=${tickMult}${forceLive ? '&refresh=true' : ''}`
      );
      if (res.ok && reqId === detailReqIdRef.current) {
        const json = await res.json();
        setDetailData(json);
      }
    } catch (err) {
      console.error('Silent Market Profile refresh failed:', err);
    } finally {
      if (reqId === detailReqIdRef.current) {
        setControlSyncing(false);
      }
    }
  };

  const openDetailModal = async (ticker, initialView = 'COMPOSITE_VP', tickMult = 1.0) => {
    const sym = String(ticker || '').toUpperCase().trim();
    if (!sym) return;
    const reqId = ++detailReqIdRef.current;
    setActiveTicker(sym);
    setDetailView(initialView);
    setTpoSubView('MULTI_5D');
    setAuctionCallout(null);
    setTpoTickMult(tickMult);
    setDetailLoading(true);
    setDetailData(null);
    try {
      const res = await fetch(`/api/market_profile/stock_analysis?ticker=${encodeURIComponent(sym)}&tick_mult=${tickMult}`);
      if (res.ok && reqId === detailReqIdRef.current) {
        const json = await res.json();
        setDetailData(json);
      }
    } catch (err) {
      console.error('Failed loading detailed Market Profile:', err);
    } finally {
      if (reqId === detailReqIdRef.current) {
        setDetailLoading(false);
      }
    }
  };

  useEffect(() => {
    if (initialTicker) {
      openDetailModal(initialTicker, 'COMPOSITE_VP');
      onClearInitialTicker?.();
    }
  }, [initialTicker]);

  // Live streaming countdown (20s during active live session detail, 45s otherwise)
  const isDetailLiveSession = Boolean(activeTicker && detailData?.tpo_profile?.is_live_session);
  useEffect(() => {
    if (!liveAutoRefresh) return undefined;
    const pollSec = isDetailLiveSession ? 20 : 45;
    setCountdownSec(pollSec);
    const id = setInterval(() => {
      setCountdownSec((prev) => {
        if (prev <= 1) {
          if (activeTicker) {
            refreshDetailSilent(activeTicker, tpoTickMult, true);
          } else {
            fetchScreener(false, true);
          }
          return pollSec;
        }
        return prev - 1;
      });
    }, 1000);
    return () => clearInterval(id);
  }, [liveAutoRefresh, activeTicker, tpoTickMult, isDetailLiveSession]);

  const handleTickScaleChange = async (newMult) => {
    if (!activeTicker) return;
    const reqId = ++detailReqIdRef.current;
    setTpoTickMult(newMult);
    setAuctionCallout(null);
    setTickScaling(true);
    try {
      const res = await fetch(`/api/market_profile/stock_analysis?ticker=${encodeURIComponent(activeTicker)}&tick_mult=${newMult}`);
      if (res.ok && reqId === detailReqIdRef.current) {
        const json = await res.json();
        setDetailData(json);
      }
    } catch (err) {
      console.error('Failed scaling TPO tick granularity:', err);
    } finally {
      if (reqId === detailReqIdRef.current) {
        setTickScaling(false);
      }
    }
  };

  const filteredStocks = useMemo(() => {
    const q = searchQuery.trim().toUpperCase();
    const list = stocks.filter((s) => {
      if (q && !s.ticker.toUpperCase().includes(q)) return false;
      if (minDailyVol > 0 && (s.avg_daily_vol_50d || 0) < minDailyVol) return false;
      if (shapeFilter !== 'ALL' && s.shape_21d !== shapeFilter) return false;
      if (openTypeFilter !== 'ALL' && s.tpo_summary?.open_type !== openTypeFilter) return false;
      if (playbookFilter === 'TPO_SIGNALS') return Boolean(s.has_tpo);
      if (playbookFilter === 'OTF_CONTROL') {
        return Boolean(s.has_tpo && ['OTF_BUYERS', 'OTF_SELLERS'].includes(s.tpo_summary?.control_state));
      }
      if (playbookFilter === 'DAY_TRADER_BALANCE') {
        return Boolean(s.has_tpo && s.tpo_summary?.control_state === 'DAY_TRADERS');
      }
      if (playbookFilter === 'UNFINISHED_AUCTION') {
        const ts = s.tpo_summary;
        return Boolean(
          s.has_tpo &&
            ts &&
            (ts.high_auction_status === 'UNFINISHED' ||
              ts.low_auction_status === 'UNFINISHED' ||
              ts.poor_high ||
              ts.poor_low ||
              ts.weak_high ||
              ts.weak_low)
        );
      }
      if (playbookFilter === 'ANOMALIES') {
        return Boolean(s.has_tpo && (s.tpo_summary?.anomaly_count || 0) > 0);
      }
      if (playbookFilter === 'NEG_GEX_IMBALANCE') {
        return Boolean(
          s.options_data?.available &&
            s.options_data.net_gex < 0 &&
            (s.playbook_key === 'BALANCE_BREAKOUT_LVN' ||
              s.playbook_key === 'VA_MIGRATION_TREND' ||
              s.va_migration_state === 'MIGRATING_HIGHER')
        );
      }
      if (playbookFilter === 'APPROACHING_AVWAP') {
        return Boolean((s.approaching_avwaps || []).length > 0);
      }
      if (playbookFilter === 'HVN_VAH_PULLBACK') {
        return Boolean(s.playbook_key === 'HVN_VAH_PULLBACK' || s.is_vah_pullback);
      }
      if (playbookFilter === 'HVN_VAL_PULLBACK') {
        return Boolean(s.playbook_key === 'HVN_VAL_PULLBACK' || s.is_val_pullback);
      }
      if (playbookFilter === 'TRAPS') return Boolean((s.vetoes || []).length > 0 || s.bias === 'BEARISH' || s.bias === 'CAUTION');
      if (playbookFilter === 'VA_MIGRATION_TREND') {
        return Boolean(
          s.playbook_key === 'VA_MIGRATION_TREND' &&
            !s.va_timeframe_conflict &&
            !(s.vetoes || []).includes('INTRADAY_TPO_CONFLICT') &&
            !(s.vetoes || []).includes('SESSION_VA_LOWER_CONFLICT')
        );
      }
      if (playbookFilter !== 'ALL' && s.playbook_key !== playbookFilter) return false;
      return true;
    });

    return [...list].sort((a, b) => {
      if (sortBy === 'va_migration') {
        if ((b.consecutive_higher_va_days || 0) !== (a.consecutive_higher_va_days || 0)) {
          return (b.consecutive_higher_va_days || 0) - (a.consecutive_higher_va_days || 0);
        }
        return (b.poc_5d_shift_pct || 0) - (a.poc_5d_shift_pct || 0);
      }
      if (sortBy === 'rr') {
        return (b.trade_plan?.risk_reward_ratio || 0) - (a.trade_plan?.risk_reward_ratio || 0);
      }
      if (sortBy === 'volume') {
        return (b.avg_daily_vol_50d || 0) - (a.avg_daily_vol_50d || 0);
      }
      return (b.amt_score || 0) - (a.amt_score || 0);
    });
  }, [stocks, searchQuery, minDailyVol, shapeFilter, openTypeFilter, playbookFilter, sortBy]);

  const openTypeCounts = useMemo(() => {
    const c = { ALL: 0, OPEN_DRIVE: 0, OPEN_TEST_DRIVE: 0, OPEN_REJECTION_REVERSE: 0, OPEN_AUCTION_OUT_VA: 0, OPEN_AUCTION_IN_VA: 0 };
    for (const s of stocks) {
      if (minDailyVol > 0 && (s.avg_daily_vol_50d || 0) < minDailyVol) continue;
      if (!s.has_tpo || !s.tpo_summary?.open_type) continue;
      c.ALL += 1;
      const ot = s.tpo_summary.open_type;
      if (c[ot] != null) c[ot] += 1;
    }
    return c;
  }, [stocks, minDailyVol]);

  const activeVpForModal = useMemo(() => {
    const horizons = detailData?.multi_horizon_vp?.horizons || {};
    return horizons[vpHorizon] || horizons['63D'] || horizons['21D'] || null;
  }, [detailData, vpHorizon]);

  const tpo = detailData?.tpo_profile || null;
  const dSum = detailData?.summary || null;
  const multiSess = tpo?.multi_session_matrix || null;
  const hasMultiSess = Boolean(multiSess && Array.isArray(multiSess.sessions) && multiSess.sessions.length >= 2);

  const handleAuctionInspect = (kind, sessObjOrAnom = null) => {
    if (!tpo) return;
    if (kind === 'OPEN_TYPE') {
      const target = sessObjOrAnom || tpo;
      const otCode = target?.open_type || tpo.open_type;
      if (!otCode) return;
      const det = target?.open_type_detail || (target === tpo ? tpo.open_type_detail : null);
      const st = getOpenTypeStyle(otCode, det);
      const dt = target?.date || tpo.date;
      setAuctionCallout((prev) => {
        if (prev && prev.kind === 'OPEN_TYPE' && prev.date === dt) return null;
        return {
          kind: 'OPEN_TYPE',
          date: dt,
          status: 'INFO',
          title: `${st.icon} ${st.label}${det?.conviction ? ` (${det.conviction} Conviction)` : ''}`,
          price: det?.open_price ?? target?.open ?? tpo.open,
          evidenceTag: det?.open_location ? String(det.open_location).replace(/_/g, ' ') : otCode.replace(/_/g, ' '),
          whyAnomaly: det?.reason || `Classified as ${st.label} based on A/B period auction response vs prior Value Area.`,
          auctionImplication: det?.playbook || 'Follow the initiative opening direction on pullbacks above/below the opening print.',
          isLatest: dt === tpo.date,
        };
      });
      return;
    }
    if (kind === 'LIVE_PRICE') {
      const lp = Number(tpo.live_price ?? tpo.close ?? 0);
      const chg = tpo.live_change_pct;
      const inVa = lp >= Number(tpo.tpo_val ?? 0) && lp <= Number(tpo.tpo_vah ?? 0);
      const vsVa = lp > Number(tpo.tpo_vah ?? 0) ? 'Above VAH (Bullish Breakout)' : lp < Number(tpo.tpo_val ?? 0) ? 'Below VAL (Bearish Extension)' : 'Inside Value Area';
      setAuctionCallout((prev) => {
        if (prev && prev.kind === 'LIVE_PRICE' && prev.date === tpo.date) return null;
        return {
          kind: 'LIVE_PRICE',
          date: tpo.date,
          status: tpo.is_live_session ? 'LIVE' : (tpo.live_price_session || 'LAST'),
          price: lp,
          reason: `Real-time price $${lp.toFixed(2)}${chg != null ? ` (${chg >= 0 ? '+' : ''}${Number(chg).toFixed(2)}%)` : ''} in TPO Period ${tpo.current_tpo_letter || '-'}: ${vsVa}${inVa ? ' · Watch 80% VA / POC magnet' : ''}.`,
          evidenceTag: `TPO ${tpo.current_tpo_letter || '-'} · ${tpo.live_price_position || 'IN_RANGE'}`,
          whyAnomaly: null,
          auctionImplication: `POC $${Number(tpo.tpo_poc).toFixed(2)} · VAL $${Number(tpo.tpo_val).toFixed(2)} – VAH $${Number(tpo.tpo_vah).toFixed(2)} · IB $${Number(tpo.ib_low).toFixed(2)}–$${Number(tpo.ib_high).toFixed(2)}`,
          isLatest: true,
        };
      });
      setTimeout(() => {
        const el = document.querySelector('[data-tpo-row="LIVE_PRICE"]') || document.querySelector('[data-testid="tpo-live-price-banner"]');
        if (el && typeof el.scrollIntoView === 'function') {
          el.scrollIntoView({ behavior: 'smooth', block: 'center' });
        }
      }, 45);
      return;
    }
    if (kind === 'ANOMALY') {
      const anom = sessObjOrAnom || tpo.anomalies?.[0];
      if (!anom) return;
      setAuctionCallout((prev) => {
        if (prev && prev.kind === 'ANOMALY' && prev.rowIdx === anom.row_idx && prev.date === tpo.date) {
          return null;
        }
        return {
          kind: 'ANOMALY',
          date: tpo.date,
          status: 'INFO',
          price: anom.price,
          reason: `${anom.badge} — ${anom.detail}`,
          evidenceTag: anom.evidence_tag || null,
          whyAnomaly: anom.why_anomaly || anom.detail || null,
          auctionImplication: anom.auction_implication || null,
          title: `${anom.badge} • ${anom.label}`,
          poor: anom.type?.includes('POOR'),
          weak: anom.type?.includes('WEAK'),
          weakRef: null,
          rowIdx: anom.row_idx,
          isLatest: true,
        };
      });
      setTimeout(() => {
        const idxEl = document.querySelector(`[data-tpo-idx="${anom.row_idx}"]`);
        if (idxEl && typeof idxEl.scrollIntoView === 'function') {
          idxEl.scrollIntoView({ behavior: 'smooth', block: 'center' });
        }
      }, 45);
      return;
    }

    const sessObj = sessObjOrAnom;
    const isLatestSess = !sessObj || sessObj.date === tpo.date;
    const targetDate = sessObj?.date || tpo.date;

    setAuctionCallout((prev) => {
      if (prev && prev.kind === kind && prev.date === targetDate) {
        return null;
      }
      if (kind === 'HIGH') {
        const status = isLatestSess ? tpo.high_auction_status : (sessObj.high_auction_status || 'UNFINISHED');
        const poor = isLatestSess ? Boolean(tpo.poor_high) : Boolean(sessObj.poor_high);
        const weak = isLatestSess ? Boolean(tpo.weak_high) : Boolean(sessObj.weak_high);
        const weakRef = isLatestSess ? tpo.weak_high_ref : null;
        const px = isLatestSess ? tpo.high : (sessObj.high ?? sessObj.tpo_vah);
        const reason = isLatestSess
          ? tpo.high_auction_reason
          : poor
          ? 'Poor High (>=2 TPOs matching high, no selling tail)'
          : weak
          ? 'Weak High (stopped mechanically at prior structural high/VA)'
          : status === 'FINISHED'
          ? 'Finished High Auction (clean rejection / excess tail)'
          : 'Unfinished High Auction (no excess tail — likely revisit magnet)';
        const matchAnom =
          isLatestSess && (poor || weak)
            ? (tpo.anomalies || []).find((a) => a.type === (poor ? 'POOR_HIGH' : 'WEAK_HIGH'))
            : null;
        return {
          kind,
          date: targetDate,
          status,
          price: px,
          reason,
          evidenceTag: matchAnom?.evidence_tag || null,
          whyAnomaly: matchAnom?.why_anomaly || null,
          auctionImplication: matchAnom?.auction_implication || null,
          poor,
          weak,
          weakRef,
          isLatest: isLatestSess,
        };
      }
      if (kind === 'LOW') {
        const status = isLatestSess ? tpo.low_auction_status : (sessObj.low_auction_status || 'UNFINISHED');
        const poor = isLatestSess ? Boolean(tpo.poor_low) : Boolean(sessObj.poor_low);
        const weak = isLatestSess ? Boolean(tpo.weak_low) : Boolean(sessObj.weak_low);
        const weakRef = isLatestSess ? tpo.weak_low_ref : null;
        const px = isLatestSess ? tpo.low : (sessObj.low ?? sessObj.tpo_val);
        const reason = isLatestSess
          ? tpo.low_auction_reason
          : poor
          ? 'Poor Low (>=2 TPOs matching low, no buying tail)'
          : weak
          ? 'Weak Low (stopped mechanically at prior structural low/VA)'
          : status === 'FINISHED'
          ? 'Finished Low Auction (clean rejection / buying tail excess)'
          : 'Unfinished Low Auction (no excess tail — likely revisit magnet)';
        const matchAnom =
          isLatestSess && (poor || weak)
            ? (tpo.anomalies || []).find((a) => a.type === (poor ? 'POOR_LOW' : 'WEAK_LOW'))
            : null;
        return {
          kind,
          date: targetDate,
          status,
          price: px,
          reason,
          evidenceTag: matchAnom?.evidence_tag || null,
          whyAnomaly: matchAnom?.why_anomaly || null,
          auctionImplication: matchAnom?.auction_implication || null,
          poor,
          weak,
          weakRef,
          isLatest: isLatestSess,
        };
      }
      if (kind === 'HALFBACK') {
        const px = isLatestSess ? tpo.session_halfback : sessObj?.session_halfback;
        return {
          kind,
          date: targetDate,
          status: 'INFO',
          price: px,
          reason: '50% intraday retracement midpoint — key equilibrium battleground between buyers and sellers.',
          poor: false,
          weak: false,
          weakRef: null,
          isLatest: isLatestSess,
        };
      }
      if (kind === 'VWAP') {
        return {
          kind,
          date: targetDate,
          status: 'INFO',
          price: tpo.session_vwap,
          title: '📊 SESSION RTH VWAP',
          reason: 'Cumulative intraday Value-Weighted Average Price — institutional execution benchmark and pullback support/resistance.',
          poor: false,
          weak: false,
          weakRef: null,
          isLatest: true,
        };
      }
      if (kind === 'WTD_AVWAP') {
        return {
          kind,
          date: targetDate,
          status: 'INFO',
          price: tpo.wtd_avwap,
          title: '📐 WEEK-TO-DATE AVWAP',
          reason: 'Cumulative VWAP anchored to Monday 09:30 ET open — multi-day institutional control line.',
          poor: false,
          weak: false,
          weakRef: null,
          isLatest: true,
        };
      }
      if (kind === 'MAX_PAIN') {
        return {
          kind,
          date: targetDate,
          status: 'INFO',
          price: tpo.max_pain_in_range,
          title: '🎯 OPTIONS MAX PAIN',
          reason: 'Strike where aggregate option buyer payout is minimized — exerts pin magnetism in positive-GEX sessions.',
          poor: false,
          weak: false,
          weakRef: null,
          isLatest: true,
        };
      }
      if (kind === 'CALL_WALL') {
        const wm = detailData?.options_data || tpo?.options_walls || detailData?.tpo_profile?.multi_session_matrix?.options_walls || {};
        const cwOi = (wm.call_wall_oi || 0).toLocaleString();
        const cwGex = wm.call_wall_gex_m != null ? ` · GEX $${wm.call_wall_gex_m}M` : '';
        const cwTier = wm.call_wall_tier ? `${wm.call_wall_tier} (${wm.call_wall_strength || '-'}/100, ${wm.call_wall_thickness || 2}px)` : '';
        return {
          kind,
          date: targetDate,
          status: 'INFO',
          price: tpo.call_wall ?? wm.call_wall,
          title: `🧱 CALL WALL (RESISTANCE)${cwTier ? ` · ${cwTier}` : ''}`,
          reason:
            wm.call_wall_gamma_reason ||
            `Peak Call Open Interest (${cwOi} OI${cwGex}) — major dealer gamma hedging ceiling/magnet.`,
          poor: false,
          weak: false,
          weakRef: null,
          isLatest: true,
        };
      }
      if (kind === 'PUT_WALL') {
        const wm = detailData?.options_data || tpo?.options_walls || detailData?.tpo_profile?.multi_session_matrix?.options_walls || {};
        const pwOi = (wm.put_wall_oi || 0).toLocaleString();
        const pwGex = wm.put_wall_gex_m != null ? ` · GEX $${wm.put_wall_gex_m}M` : '';
        const pwTier = wm.put_wall_tier ? `${wm.put_wall_tier} (${wm.put_wall_strength || '-'}/100, ${wm.put_wall_thickness || 2}px)` : '';
        return {
          kind,
          date: targetDate,
          status: 'INFO',
          price: tpo.put_wall ?? wm.put_wall,
          title: `🧱 PUT WALL (SUPPORT)${pwTier ? ` · ${pwTier}` : ''}`,
          reason:
            wm.put_wall_gamma_reason ||
            `Peak Put Open Interest (${pwOi} OI${pwGex}) — major institutional options support floor.`,
          poor: false,
          weak: false,
          weakRef: null,
          isLatest: true,
        };
      }
      if (kind === 'AVWAP_ANCHOR') {
        const av = sessObjOrAnom || {};
        const avRows = tpo?.tpo_rows || [];
        const matchIdx = avRows.findIndex((r) => (r.avwap_tags || []).some((tg) => tg.key === av.key));
        return {
          kind,
          date: targetDate,
          status: 'INFO',
          price: av.price,
          title: `📐 ${av.label || 'ANCHORED VWAP'}${av.direction_label ? ` · ${av.direction_label}` : ''}`,
          reason:
            av.reason ||
            `Anchored VWAP (${av.anchor_date || 'Anchor'}) at $${Number(av.price || 0).toFixed(2)} — ${av.dist_pct >= 0 ? `+${av.dist_pct}% above` : `${av.dist_pct}% below`} spot.`,
          poor: false,
          weak: false,
          weakRef: null,
          rowIdx: matchIdx >= 0 ? matchIdx : null,
          isLatest: true,
        };
      }
      if (kind === 'WEEK_HIGH' || kind === 'WEEK_LOW') {
        const isWkHi = kind === 'WEEK_HIGH';
        return {
          kind,
          date: targetDate,
          status: 'INFO',
          price: isWkHi ? tpo.week_high : tpo.week_low,
          reason: `${isWkHi ? 'Current Week High' : 'Current Week Low'}${tpo.prev_week_high ? ` (Prior Week Range: $${tpo.prev_week_low} – $${tpo.prev_week_high})` : ''}.`,
          poor: false,
          weak: false,
          weakRef: null,
          isLatest: true,
        };
      }
      return null;
    });

    setTimeout(() => {
      const rowEl = document.querySelector(`[data-tpo-row="${kind}"]`);
      if (rowEl && typeof rowEl.scrollIntoView === 'function') {
        rowEl.scrollIntoView({ behavior: 'smooth', block: 'center' });
      }
    }, 45);
  };

  const buildAmtHandoffOpts = (rec, multiVp = null) => {
    const lvns63 = rec?.lvns_63d || (multiVp?.horizons?.['63D']?.lvns || []).map((l) => l.price);
    return {
      preset: '1D_1Y',
      anchorLabel: 'AMT Volume Profile',
      amtLevels: {
        naked_vpocs: (rec?.naked_vpocs || []).slice(0, 3),
        lvns: (lvns63 || []).slice(0, 2),
        va_21d: rec?.levels_summary?.['21d'] || null,
      },
    };
  };

  return (
    <div className="mp-container">
      {/* 1. HEADER & 5-KPI POSTURE RIBBON */}
      <div className="mp-hero">
        <div className="mp-hero-top">
          <div className="mp-title-area">
            <h1>
              <Layers size={26} color="#38bdf8" /> Market Profile & Volume Profile Terminal
            </h1>
            <div className="mp-subtitle">
              Auction Market Theory (AMT) • 5-Day Visual 30m TPO (A–M) • Buy/Sell Volume Delta • Developing VA Curves • Naked VPOCs
              {lastUpdated && <span style={{ color: '#64748b' }}> • Updated {lastUpdated}</span>}
            </div>
          </div>

          <div className="mp-hero-actions">
            <form
              className="mp-lookup-form"
              onSubmit={(e) => {
                e.preventDefault();
                if (lookupInput.trim()) openDetailModal(lookupInput.trim());
              }}
            >
              <Search size={14} color="#38bdf8" />
              <input
                className="mp-lookup-input"
                placeholder="TICKER (NVDA)"
                value={lookupInput}
                onChange={(e) => setLookupInput(e.target.value)}
              />
              <button type="submit" className="mp-lookup-btn">
                Analyze TPO/VP
              </button>
            </form>
            <button
              type="button"
              className={`mp-pill ${liveAutoRefresh ? 'live-on' : ''}`}
              onClick={() => setLiveAutoRefresh((v) => !v)}
              title="Live 45s auto-streaming from Market Profile Daemon"
            >
              {liveAutoRefresh && <span className="mp-live-dot" />}
              <Radio size={13} />
              {liveAutoRefresh
                ? `LIVE · ${countdownSec}s${liveMode?.session ? ` (${liveMode.session})` : ''}`
                : 'LIVE PAUSED'}
            </button>
            <button
              type="button"
              className="mp-refresh-btn"
              onClick={() => fetchScreener(true, false)}
              disabled={refreshing}
            >
              <RefreshCw size={15} className={refreshing ? 'spin' : ''} />
              {refreshing ? 'Scanning...' : 'Refresh Scan'}
            </button>
            <button
              type="button"
              className={`mp-pill ${showInfoGuide ? 'active' : ''}`}
              onClick={() => setShowInfoGuide((v) => !v)}
              title="Open Market Profile (30m TPO) &amp; Volume Profile AMT Info Guide"
            >
              <Info size={13} /> Info Guide
            </button>
          </div>
        </div>

        {showInfoGuide && (
          <TerminalInfoGuide
            title="Market Profile (30m TPO) &amp; Volume Profile AMT Guide"
            accentColor="#38bdf8"
            tabs={MARKET_PROFILE_GUIDE_TABS}
            onClose={() => setShowInfoGuide(false)}
          />
        )}

        <div className="mp-kpi-ribbon">
          <div className="mp-kpi-card">
            <span className="mp-kpi-label">Liquid Universe</span>
            <span className="mp-kpi-val" style={{ color: '#38bdf8' }}>
              {stocks.length}
            </span>
            <span className="mp-kpi-sub">Vol ≥ 2M/d ({stocks.filter((s) => s.is_live_price).length} live prices)</span>
          </div>
          <div className="mp-kpi-card">
            <span className="mp-kpi-label">Higher VA Migration</span>
            <span className="mp-kpi-val" style={{ color: '#10b981' }}>
              {posture?.pct_higher_va ?? 0}%
            </span>
            <span className="mp-kpi-sub">{posture?.higher_va_count ?? 0} stocks shifting up</span>
          </div>
          <div className="mp-kpi-card">
            <span className="mp-kpi-label">Balance Breakouts (LVN)</span>
            <span className="mp-kpi-val" style={{ color: '#a78bfa' }}>
              {posture?.balance_breakout_count ?? 0}
            </span>
            <span className="mp-kpi-sub">{posture?.above_21d_vah_count ?? 0} above 21D VAH</span>
          </div>
          <div className="mp-kpi-card">
            <span className="mp-kpi-label">Live 30m TPO Enriched</span>
            <span className="mp-kpi-val" style={{ color: '#fbbf24' }}>
              {stocks.filter((s) => s.has_tpo).length}
            </span>
            <span className="mp-kpi-sub">{posture?.tpo_anomaly_count ?? 0} with TPO signals</span>
          </div>
          <div className="mp-kpi-card">
            <span className="mp-kpi-label">Traps & TPO Conflicts</span>
            <span className="mp-kpi-val" style={{ color: '#f43f5e' }}>
              {posture?.trap_count ?? 0}
            </span>
            <span className="mp-kpi-sub">{posture?.regime_label || 'AMT Posture Active'}</span>
          </div>
        </div>
      </div>

      {/* LIVE AMT ALERT TAPE */}
      {liveMode?.tape?.length > 0 && (
        <div className="mp-live-tape">
          <span
            style={{
              flex: '0 0 auto',
              fontSize: '0.67rem',
              fontWeight: 900,
              fontFamily: 'monospace',
              color: '#38bdf8',
              display: 'inline-flex',
              alignItems: 'center',
              gap: '5px',
              paddingRight: '0.35rem',
              borderRight: '1px solid rgba(148,163,184,0.2)',
            }}
          >
            <span className="mp-live-dot" /> AMT AUCTION TAPE
          </span>
          {liveMode.tape.map((ev) => {
            const bear = ev.side === 'BEARISH';
            return (
              <button
                key={ev.id}
                type="button"
                className="mp-tape-chip"
                onClick={() => openDetailModal(ev.ticker, 'COMPOSITE_VP')}
                title={ev.detail || ev.label}
              >
                {ev.is_new && (
                  <span style={{ background: '#38bdf8', color: '#04101d', fontWeight: 900, padding: '0 4px', borderRadius: '3px', fontSize: '0.58rem' }}>
                    NEW
                  </span>
                )}
                <strong style={{ color: '#f8fafc' }}>{ev.ticker}</strong>
                <span style={{ color: bear ? '#fda4af' : '#34d399' }}>${Number(ev.price || 0).toFixed(2)}</span>
                <span style={{ color: '#94a3b8' }}>{ev.label}</span>
                {ev.shape && <span style={{ color: '#7dd3fc' }}>{String(ev.shape).replace('_', '-')}</span>}
                <span style={{ color: '#64748b', fontSize: '0.6rem' }}>{ev.time}</span>
              </button>
            );
          })}
        </div>
      )}

      {/* 2. PLAYBOOK FILTER BAR & SHAPE/VOLUME CONTROLS */}
      <div className="mp-toolbar">
        <div className="mp-filter-row">
          {PLAYBOOK_FILTERS.map((pf) => (
            <button
              key={pf.id}
              type="button"
              className={`mp-pill ${playbookFilter === pf.id ? 'active' : ''} ${pf.id === 'TRAPS' ? 'mp-pill-trap' : ''}`}
              onClick={() => setPlaybookFilter(pf.id)}
            >
              {pf.label}
            </button>
          ))}
        </div>

        <div className="mp-controls-row">
          <div className="mp-filter-row">
            {SHAPE_FILTERS.map((sf) => (
              <button
                key={sf.id}
                type="button"
                className={`mp-pill ${shapeFilter === sf.id ? 'active' : ''}`}
                onClick={() => setShapeFilter(sf.id)}
              >
                {sf.label}
              </button>
            ))}
          </div>

          <div className="mp-filter-row" data-testid="mp-open-type-filters">
            {OPEN_TYPE_FILTERS.map((of) => {
              const cnt = openTypeCounts[of.id] || 0;
              return (
                <button
                  key={of.id}
                  type="button"
                  data-testid={`mp-open-filter-${of.id}`}
                  className={`mp-pill ${openTypeFilter === of.id ? 'active' : ''}`}
                  onClick={() => setOpenTypeFilter(of.id)}
                  style={{ fontSize: '0.67rem', padding: '0.2rem 0.55rem' }}
                >
                  {of.label}{cnt > 0 || of.id === 'ALL' ? ` (${cnt})` : ''}
                </button>
              );
            })}
          </div>

          <div style={{ display: 'flex', alignItems: 'center', gap: '0.6rem', flexWrap: 'wrap' }}>
            <input
              type="text"
              placeholder="Filter ticker..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              className="mp-select"
              style={{ width: '125px' }}
            />
            <select
              className="mp-select"
              value={minDailyVol}
              onChange={(e) => setMinDailyVol(Number(e.target.value))}
            >
              <option value={2000000}>Vol ≥ 2M/d</option>
              <option value={5000000}>Vol ≥ 5M/d</option>
              <option value={10000000}>Vol ≥ 10M/d</option>
              <option value={0}>All (incl. ETFs)</option>
            </select>
            <select
              className="mp-select"
              value={sortBy}
              onChange={(e) => setSortBy(e.target.value)}
            >
              <option value="amt_score">Sort: AMT Score</option>
              <option value="va_migration">Sort: VA Migration</option>
              <option value="rr">Sort: Risk/Reward</option>
              <option value="volume">Sort: Daily Volume</option>
            </select>
            <span style={{ fontSize: '0.78rem', color: '#94a3b8', fontFamily: 'monospace' }}>
              Showing <strong style={{ color: '#38bdf8' }}>{filteredStocks.length}</strong> setups
            </span>
          </div>
        </div>
      </div>

      {/* 3. SCREENER CARDS GRID */}
      {loading ? (
        <div style={{ padding: '3rem', textAlign: 'center', color: '#94a3b8', fontFamily: 'monospace' }}>
          <Loader size={22} className="spin" style={{ marginBottom: '0.5rem' }} />
          <div>Scanning DuckDB lakehouse & computing multi-horizon Volume Profiles + 30m TPO...</div>
        </div>
      ) : (
        <div className="mp-cards-grid">
          {filteredStocks.slice(0, 90).map((s) => {
            const hasTpoConflict =
              (s.vetoes || []).includes('INTRADAY_TPO_CONFLICT') ||
              (s.vetoes || []).includes('SESSION_VA_LOWER_CONFLICT') ||
              Boolean(s.va_timeframe_conflict);
            const isBear = s.bias === 'BEARISH' || (s.vetoes || []).includes('FAILED_AUCTION_VAH_TRAP');
            const scColor = s.amt_score >= 78 ? '#10b981' : s.amt_score >= 62 ? '#38bdf8' : s.amt_score >= 48 ? '#fbbf24' : '#f43f5e';
            const lv21 = s.levels_summary?.['21d'] || {};
            const tp = s.trade_plan || {};
            const nvp = (s.naked_vpocs || [])[0];
            const netDelta = Number(s.net_delta_pct_21d || 0);
            const flashCls = flashMap[s.ticker] === 'up' ? 'mp-card-flash-up' : flashMap[s.ticker] === 'dn' ? 'mp-card-flash-dn' : '';

            return (
              <div
                key={s.ticker}
                className={`mp-card ${isBear ? 'mp-card-trap' : hasTpoConflict ? 'mp-card-caution' : ''} ${flashCls}`}
              >
                <div className="mp-card-header">
                  <div className="mp-card-ticker-block">
                    <div className="mp-card-ticker-row">
                      <span className="mp-card-ticker">{s.ticker}</span>
                      <span className="mp-card-price">${Number(s.price || 0).toFixed(2)}</span>
                      {s.is_live_price && (
                        <span className="mp-live-pill" title="Live RTH price from intraday feed">
                          <span className="mp-live-dot" /> LIVE
                        </span>
                      )}
                      <span
                        style={{
                          fontSize: '0.76rem',
                          fontWeight: 700,
                          fontFamily: 'monospace',
                          color: (s.pct_change || 0) >= 0 ? '#10b981' : '#ef4444',
                        }}
                      >
                        {(s.pct_change || 0) >= 0 ? '+' : ''}
                        {Number(s.pct_change || 0).toFixed(2)}%
                      </span>
                    </div>
                    <span style={{ fontSize: '0.72rem', color: '#94a3b8', fontFamily: 'monospace' }}>
                      {(Number(s.avg_daily_vol_50d || 0) / 1e6).toFixed(1)}M/d • RVOL {s.rvol}x • Δ{' '}
                      <strong style={{ color: netDelta >= 0 ? '#34d399' : '#fb7185' }}>
                        {netDelta >= 0 ? '+' : ''}
                        {netDelta.toFixed(1)}%
                      </strong>
                    </span>
                  </div>

                  <span
                    className="mp-score-badge"
                    style={{
                      background: `${scColor}1f`,
                      border: `1px solid ${scColor}66`,
                      color: scColor,
                    }}
                  >
                    AMT {s.amt_score}
                  </span>
                </div>

                {/* Badges */}
                <div className="mp-badge-row">
                  <span
                    className="mp-tag"
                    style={{
                      color: isBear ? '#fda4af' : hasTpoConflict ? '#fde68a' : '#6ee7b7',
                      borderColor: isBear ? 'rgba(244,63,94,0.45)' : hasTpoConflict ? 'rgba(245,158,11,0.5)' : 'rgba(16,185,129,0.4)',
                    }}
                  >
                    {s.playbook_label}
                  </span>
                  <span className="mp-tag" style={{ color: '#7dd3fc' }}>
                    {s.shape_21d?.replace('_', '-')}
                  </span>
                  {s.has_tpo && s.tpo_summary && (
                    <span
                      className="mp-tag"
                      style={{ color: '#fde68a', borderColor: 'rgba(251, 191, 36, 0.45)', background: 'rgba(245, 158, 11, 0.14)' }}
                    >
                      TPO {s.tpo_summary.day_type?.replace('_', ' ')}
                    </span>
                  )}
                  {s.has_tpo && s.tpo_summary?.open_type && (() => {
                    const otSt = getOpenTypeStyle(s.tpo_summary.open_type, s.tpo_summary.open_type_detail);
                    const otDet = s.tpo_summary.open_type_detail;
                    return (
                      <span
                        className="mp-tag"
                        data-testid="card-open-type-pill"
                        title={otDet ? `${otDet.conviction} Conviction · ${otDet.reason} · Playbook: ${otDet.playbook}` : otSt.label}
                        style={{ color: otSt.color, borderColor: otSt.border, background: otSt.bg, fontWeight: 800 }}
                      >
                        {otSt.icon} {otSt.label}
                      </span>
                    );
                  })()}
                  {s.has_tpo && (s.tpo_summary?.anomaly_count || 0) > 0 && (
                    <span
                      className="mp-tag"
                      style={{ color: '#fdba74', borderColor: 'rgba(251, 146, 60, 0.5)', background: 'rgba(251, 146, 60, 0.14)' }}
                      title={s.tpo_summary?.top_anomalies?.[0]?.why_anomaly || ''}
                    >
                      ⚡ {s.tpo_summary.anomaly_count} Anom{s.tpo_summary.anomaly_count > 1 ? 's' : ''}
                    </span>
                  )}
                  {s.session_va_vs_prev &&
                    s.session_va_vs_prev.startsWith('LOWER') &&
                    (s.va_migration_state || '').includes('HIGHER') && (
                      <span
                        className="mp-tag"
                        data-testid="card-session-va-conflict"
                        title={
                          s.tpo_conflict_reason ||
                          `5D/21D VA is ${s.va_migration_state}, while TODAY's session VA moved ${s.session_va_vs_prev}`
                        }
                        style={{
                          color: '#fda4af',
                          borderColor: 'rgba(244, 63, 94, 0.5)',
                          background: 'rgba(244, 63, 94, 0.14)',
                        }}
                      >
                        ⬇ Today VA: {s.session_va_vs_prev.replace(/_/g, ' ')}
                      </span>
                    )}
                  {s.has_tpo && s.tpo_summary?.control_state && (
                    <span
                      className="mp-tag"
                      data-testid="card-control-pill"
                      title={`${s.tpo_summary.control_label || s.tpo_summary.control_state} (${s.tpo_summary.otf_confidence ?? '-'}%) · Streak: ${s.tpo_summary.otf_streak_span || s.tpo_summary.otf_direction || 'Rotational'} · Activity: ${(s.tpo_summary.activity_type || '').replace(/_/g, ' ')}${(s.tpo_summary.drivers || []).length ? ' · ' + s.tpo_summary.drivers.join(' | ') : ''}`}
                      style={{
                        color:
                          s.tpo_summary.control_state === 'OTF_BUYERS'
                            ? '#34d399'
                            : s.tpo_summary.control_state === 'OTF_SELLERS'
                            ? '#fda4af'
                            : s.tpo_summary.control_state === 'OTF_TRANSITION'
                            ? '#67e8f9'
                            : '#cbd5e1',
                        borderColor:
                          s.tpo_summary.control_state === 'OTF_BUYERS'
                            ? 'rgba(16, 185, 129, 0.5)'
                            : s.tpo_summary.control_state === 'OTF_SELLERS'
                            ? 'rgba(244, 63, 94, 0.5)'
                            : s.tpo_summary.control_state === 'OTF_TRANSITION'
                            ? 'rgba(34, 211, 238, 0.5)'
                            : 'rgba(148, 163, 184, 0.4)',
                        background:
                          s.tpo_summary.control_state === 'OTF_BUYERS'
                            ? 'rgba(16, 185, 129, 0.14)'
                            : s.tpo_summary.control_state === 'OTF_SELLERS'
                            ? 'rgba(244, 63, 94, 0.14)'
                            : s.tpo_summary.control_state === 'OTF_TRANSITION'
                            ? 'rgba(34, 211, 238, 0.14)'
                            : 'rgba(148, 163, 184, 0.1)',
                      }}
                    >
                      {s.tpo_summary.control_state === 'OTF_BUYERS' || s.tpo_summary.control_state === 'OTF_SELLERS'
                        ? `🏛️ ${s.tpo_summary.control_short} ${s.tpo_summary.otf_confidence ?? ''}%`
                        : s.tpo_summary.control_state === 'OTF_TRANSITION'
                        ? '⚡ OTF SHIFT'
                        : '⚖️ DAY TRADERS'}
                      {s.tpo_summary.rotation_factor != null
                        ? ` · RF ${s.tpo_summary.rotation_factor >= 0 ? '+' : ''}${s.tpo_summary.rotation_factor}`
                        : ''}
                    </span>
                  )}
                  {s.options_data?.available && (
                    <span
                      className="mp-tag"
                      title={`Net GEX $${s.options_data.net_gex}M · Call ${s.options_data.call_vol_pct}% · IV Rank ${s.options_data.iv_rank}% · Max Pain $${s.options_data.max_pain ?? '-'}`}
                      style={{
                        color: s.options_data.net_gex < 0 ? '#fda4af' : '#7dd3fc',
                        borderColor: s.options_data.net_gex < 0 ? 'rgba(244,63,94,0.45)' : 'rgba(56,189,248,0.4)',
                        background: s.options_data.net_gex < 0 ? 'rgba(244,63,94,0.12)' : 'rgba(56,189,248,0.1)',
                      }}
                    >
                      GEX {s.options_data.net_gex >= 0 ? '+' : ''}${s.options_data.net_gex}M · {s.options_data.call_vol_pct}%C
                    </span>
                  )}
                  {s.nearest_avwap && (
                    <span
                      className="mp-tag"
                      title={s.nearest_avwap.reason}
                      style={{
                        color: s.nearest_avwap.status === 'AT_LEVEL' ? '#67e8f9' : s.nearest_avwap.role === 'SUPPORT_TEST' ? '#34d399' : '#fbbf24',
                        borderColor: s.nearest_avwap.status === 'AT_LEVEL' ? 'rgba(34,211,238,0.55)' : s.nearest_avwap.role === 'SUPPORT_TEST' ? 'rgba(16,185,129,0.5)' : 'rgba(245,158,11,0.5)',
                        background: s.nearest_avwap.status === 'AT_LEVEL' ? 'rgba(34,211,238,0.16)' : s.nearest_avwap.role === 'SUPPORT_TEST' ? 'rgba(16,185,129,0.14)' : 'rgba(245,158,11,0.14)',
                      }}
                    >
                      📐 {s.nearest_avwap.direction_label}: {s.nearest_avwap.label} ${Number(s.nearest_avwap.price).toFixed(2)} ({s.nearest_avwap.dist_pct >= 0 ? '+' : ''}{s.nearest_avwap.dist_pct}%)
                      {(s.approaching_avwaps?.length || 0) >= 2 ? ` · +${s.approaching_avwaps.length - 1} Pinch` : ''}
                    </span>
                  )}
                  {(s.vetoes || []).map((v, vi) => {
                    const isConflictVeto = v === 'INTRADAY_TPO_CONFLICT' || v === 'SESSION_VA_LOWER_CONFLICT';
                    return (
                      <span
                        key={vi}
                        title={isConflictVeto ? (s.tpo_conflict_reason || 'Intraday / Session VA Conflict') : v}
                        className="mp-tag"
                        style={{
                          color: isConflictVeto ? '#fde68a' : '#fda4af',
                          borderColor: isConflictVeto ? 'rgba(245,158,11,0.55)' : 'rgba(244,63,94,0.45)',
                          background: isConflictVeto ? 'rgba(245,158,11,0.16)' : 'rgba(244,63,94,0.12)',
                        }}
                      >
                        ⚠ {v.replace(/_/g, ' ')}
                      </span>
                    );
                  })}
                </div>

                {/* Mini SVG Price + Histogram */}
                <CardMiniProfileSvg sparkline={s.sparkline} />

                {/* 3-Column Multi-Horizon Telemetry */}
                <div className="mp-telemetry-grid">
                  <div className="mp-tele-cell">
                    <div className="mp-tele-lbl">21D VA (VAL–VAH)</div>
                    <div className="mp-tele-val">${lv21.val}–${lv21.vah}</div>
                  </div>
                  <div className="mp-tele-cell">
                    <div className="mp-tele-lbl">5D POC Shift</div>
                    <div
                      className="mp-tele-val"
                      style={{ color: (s.poc_5d_shift_pct || 0) >= 0 ? '#10b981' : '#f43f5e' }}
                    >
                      {(s.poc_5d_shift_pct || 0) >= 0 ? '+' : ''}
                      {s.poc_5d_shift_pct}% ({s.consecutive_higher_va_days}d↑)
                    </div>
                  </div>
                  <div className="mp-tele-cell">
                    <div className="mp-tele-lbl">{nvp ? `nVPOC (${nvp.horizon})` : '21D POC'}</div>
                    <div className="mp-tele-val" style={{ color: nvp ? '#f472b6' : '#fbbf24' }}>
                      {nvp ? `$${nvp.price} (${nvp.dist_pct > 0 ? '+' : ''}${nvp.dist_pct}%)` : `$${lv21.poc}`}
                    </div>
                  </div>
                </div>

                {/* VAL / VAH / HVN Structural Strength Strip */}
                {s.level_strength && (
                  <div className="mp-strength-strip">
                    {[
                      { key: 'val', lbl: 'VAL', st: s.level_strength.val },
                      { key: 'vah', lbl: 'VAH', st: s.level_strength.vah },
                      { key: 'hvn', lbl: 'HVN', st: s.level_strength.hvn },
                    ].map(({ key, lbl, st }) => {
                      const tCol = strengthTierColor(st?.tier);
                      return (
                        <div
                          key={key}
                          className="mp-strength-pill"
                          style={{ borderColor: `${tCol}55` }}
                          title={st?.reason || `${lbl} structural strength`}
                        >
                          <span style={{ color: '#94a3b8', fontWeight: 700 }}>{lbl}</span>
                          <span style={{ color: tCol, fontWeight: 900 }}>
                            {st ? `${st.tier.slice(0, 4)} ${st.score}` : '-'}
                          </span>
                        </div>
                      );
                    })}
                  </div>
                )}

                {/* Top Anomaly Reason Preview */}
                {s.has_tpo && (s.tpo_summary?.top_anomalies?.length || 0) > 0 && (() => {
                  const topA = s.tpo_summary.top_anomalies[0];
                  const extraCnt = Math.max(0, (s.tpo_summary.anomaly_count || 1) - 1);
                  return (
                    <div className="mp-card-anomaly-box" data-testid="card-anomaly-reason" title={topA.why_anomaly || ''}>
                      <div className="mp-card-anomaly-head">
                        <span style={{ color: '#fdba74', fontWeight: 900 }}>
                          {topA.badge} ${Number(topA.price).toFixed(2)}
                        </span>
                        {topA.evidence_tag && (
                          <span className="tpo-anom-evidence">{topA.evidence_tag}</span>
                        )}
                        {extraCnt > 0 && (
                          <span style={{ marginLeft: 'auto', color: '#94a3b8', fontSize: '0.62rem' }}>
                            +{extraCnt} more
                          </span>
                        )}
                      </div>
                      <div className="mp-card-anomaly-why">
                        <strong style={{ color: '#fde68a' }}>Why:</strong> {topA.why_anomaly}
                      </div>
                    </div>
                  );
                })()}

                {/* Trade Plan Strip */}
                <div className="mp-trade-strip">
                  <span style={{ color: '#94a3b8' }}>
                    Entry <strong style={{ color: '#e2e8f0' }}>{tp.entry_zone}</strong>
                  </span>
                  <span style={{ color: '#fb7185' }}>Stop ${tp.invalidation_stop}</span>
                  <span style={{ color: '#34d399' }}>
                    T1 ${tp.target_1} ({tp.risk_reward_ratio}R)
                  </span>
                </div>

                {/* Actions */}
                <div className="mp-card-actions">
                  <button
                    type="button"
                    className="mp-btn-primary"
                    onClick={() => openDetailModal(s.ticker, s.has_tpo ? 'TPO_30M' : 'COMPOSITE_VP')}
                  >
                    <Activity size={14} /> Inspect TPO & VP
                  </button>
                  {onInspectFootprint && (
                    <button
                      type="button"
                      className="mp-btn-secondary"
                      onClick={() => onInspectFootprint(s.ticker)}
                      title="Open ATR-Binned Footprint Order-Flow Workbench"
                    >
                      👣 Footprint
                    </button>
                  )}
                  {onInspectDeepChart && (
                    <button
                      type="button"
                      className="mp-btn-secondary"
                      onClick={() => onInspectDeepChart(s.ticker, buildAmtHandoffOpts(s))}
                    >
                      <BarChart2 size={14} /> Deep Charting
                    </button>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      )}

      {/* 4. FULL-WIDTH DEEP AMT WORKBENCH MODAL */}
      {activeTicker && createPortal(
        <div className={`mp-modal-overlay ${isFullChart ? 'mp-overlay-fullchart' : ''}`} onClick={closeModal}>
          <div className={`mp-modal ${isFullChart ? 'mp-modal-fullchart' : ''}`} onClick={(e) => e.stopPropagation()}>
            <div className="mp-modal-header">
              <div>
                <div style={{ display: 'flex', alignItems: 'center', gap: '0.65rem', flexWrap: 'wrap' }}>
                  <h2 style={{ margin: 0, fontSize: '1.35rem', fontFamily: 'monospace', color: '#38bdf8' }}>
                    {activeTicker} — Institutional AMT Workbench
                  </h2>
                  {dSum && (
                    <span className="mp-tag" style={{ color: '#6ee7b7', borderColor: 'rgba(16,185,129,0.5)' }}>
                      {dSum.playbook_label} • Score {dSum.amt_score}/100
                    </span>
                  )}
                  {dSum?.tpo_conflict_reason && (
                    <span className="mp-tag" style={{ color: '#fde68a', borderColor: 'rgba(245,158,11,0.55)', background: 'rgba(245,158,11,0.16)' }}>
                      ⚠ {dSum.tpo_conflict_reason}
                    </span>
                  )}
                </div>
                {dSum && (
                  <div style={{ fontSize: '0.78rem', color: '#94a3b8', marginTop: '4px', fontFamily: 'monospace' }}>
                    Price ${dSum.price} {dSum.is_live_price ? '(LIVE)' : ''} ({dSum.pct_change >= 0 ? '+' : ''}{dSum.pct_change}%) • 50D Avg Vol {(dSum.avg_daily_vol_50d / 1e6).toFixed(2)}M/d • 21D Net Δ {dSum.net_delta_pct_21d >= 0 ? '+' : ''}{dSum.net_delta_pct_21d}% • 5D/21D VA: {dSum.va_migration_state?.replace(/_/g, ' ')}
                    {dSum.session_va_vs_prev && dSum.session_va_vs_prev !== 'NEUTRAL' && (() => {
                      const sv = dSum.session_va_vs_prev;
                      const isHigher = sv.startsWith('HIGHER');
                      const isLower = sv.startsWith('LOWER');
                      return (
                        <span
                          data-testid="modal-today-va-badge"
                          style={{
                            marginLeft: '6px',
                            fontWeight: 800,
                            color: isHigher ? '#34d399' : isLower ? '#fb7185' : '#94a3b8',
                          }}
                        >
                          • {isLower ? '⚠ ' : ''}Today VA: {sv.replace(/_/g, ' ')}
                        </span>
                      );
                    })()}
                  </div>
                )}
              </div>

              <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', flexWrap: 'wrap' }}>
                <button
                  type="button"
                  className={`mp-pill ${liveAutoRefresh ? 'live-on' : ''}`}
                  onClick={() => setLiveAutoRefresh((v) => !v)}
                  title="Auto-stream live TPO & VP updates every 45s"
                  style={{ fontSize: '0.72rem' }}
                >
                  {liveAutoRefresh && <span className="mp-live-dot" />}
                  <Radio size={12} />
                  {liveAutoRefresh ? `LIVE ${countdownSec}s` : 'LIVE PAUSED'}
                </button>
                <button
                  type="button"
                  className={`mp-pill ${detailView === 'COMPOSITE_VP' ? 'active' : ''}`}
                  onClick={() => setDetailView('COMPOSITE_VP')}
                >
                  📊 Composite Volume Profile + Price
                </button>
                <button
                  type="button"
                  className={`mp-pill ${detailView === 'TPO_30M' ? 'active' : ''}`}
                  onClick={() => setDetailView('TPO_30M')}
                >
                  🔤 Live 30m TPO Market Profile (A–M)
                </button>
                <button
                  type="button"
                  className={`mp-pill ${isFullChart ? 'active' : ''}`}
                  onClick={() => setIsFullChart((v) => !v)}
                  title="Expand chart to full viewport (Esc to exit)"
                >
                  {isFullChart ? (
                    <>
                      <Minimize2 size={13} style={{ verticalAlign: 'middle', marginRight: 4 }} />
                      Exit Full Chart
                    </>
                  ) : (
                    <>
                      <Maximize2 size={13} style={{ verticalAlign: 'middle', marginRight: 4 }} />
                      Full Chart
                    </>
                  )}
                </button>
                {onInspectFootprint && (
                  <button
                    type="button"
                    className="mp-btn-secondary"
                    onClick={() => {
                      const sym = activeTicker;
                      closeModal();
                      onInspectFootprint(sym);
                    }}
                    title="Inspect ATR-Binned Footprint Order-Flow Workbench"
                  >
                    👣 Footprint
                  </button>
                )}
                {onInspectDeepChart && (
                  <button
                    type="button"
                    className="mp-btn-secondary"
                    onClick={() => {
                      const sym = activeTicker;
                      const opts = buildAmtHandoffOpts(dSum, detailData?.multi_horizon_vp);
                      closeModal();
                      onInspectDeepChart(sym, opts);
                    }}
                  >
                    <BarChart2 size={14} /> Open in Deep Charting
                  </button>
                )}
                <button
                  type="button"
                  onClick={closeModal}
                  style={{ background: 'transparent', border: '1px solid rgba(148,163,184,0.3)', color: '#cbd5e1', borderRadius: '6px', padding: '0.35rem', cursor: 'pointer' }}
                >
                  <X size={18} />
                </button>
              </div>
            </div>

            {detailLoading ? (
              <div style={{ padding: '3rem', textAlign: 'center', color: '#94a3b8', fontFamily: 'monospace' }}>
                Loading multi-horizon Volume Profiles, Buy/Sell Delta, Developing VA, and 5-day 30m TPO for {activeTicker}...
              </div>
            ) : !detailData || detailData.error ? (
              <div style={{ padding: '2rem', color: '#f87171', fontFamily: 'monospace' }}>
                {detailData?.error || 'Failed to load Market Profile data.'}
              </div>
            ) : (
              <div className={`mp-workbench-body ${isFullChart ? 'mp-workbench-fullchart' : ''}`}>
                {/* LEFT CHART / TPO MATRIX */}
                <div className="mp-panel">
                  {detailView === 'COMPOSITE_VP' ? (
                    <div style={{ display: 'flex', flexDirection: 'column', gap: '0.75rem' }}>
                      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.5rem' }}>
                        <div style={{ display: 'flex', gap: '0.4rem' }}>
                          {['21D', '63D', 'YTD', '252D'].map((hz) => (
                            <button
                              key={hz}
                              type="button"
                              className={`mp-pill ${vpHorizon === hz ? 'active' : ''}`}
                              onClick={() => setVpHorizon(hz)}
                            >
                              {hz} Profile
                            </button>
                          ))}
                        </div>
                      </div>

                      <ApproachingAvwapBanner
                        approaching={detailData?.avwap_suite?.approaching_avwaps}
                        onInspect={(av) =>
                          handleAuctionInspect(
                            av.key === 'session_vwap' ? 'VWAP' : av.key === 'wtd_avwap' ? 'WTD_AVWAP' : 'AVWAP_ANCHOR',
                            av
                          )
                        }
                      />

                      <CompositeVolumeProfileChart
                        candles={detailData.candles}
                        vpData={activeVpForModal}
                        tradePlan={dSum?.trade_plan}
                        developingVa={detailData.developing_va}
                        tpo={tpo}
                        avwapSuite={detailData.avwap_suite}
                        optionsData={detailData.options_data}
                        levelStrength={dSum?.level_strength}
                        isFullChart={isFullChart}
                        onToggleFullChart={() => setIsFullChart((v) => !v)}
                      />

                      {activeVpForModal && (
                        <div style={{ display: 'flex', gap: '0.6rem', flexWrap: 'wrap', fontSize: '0.72rem', fontFamily: 'monospace' }}>
                          {(activeVpForModal.hvns || []).map((h, i) => {
                            const hCol = strengthTierColor(h.tier);
                            return (
                              <span
                                key={i}
                                className="mp-tag"
                                title={h.reason || ''}
                                style={{ color: hCol, borderColor: `${hCol}66` }}
                              >
                                HVN ${h.price} ({h.ratio_to_mean}x avg{h.tier ? ` · ${h.tier} ${h.score}` : ''})
                              </span>
                            );
                          })}
                          {(activeVpForModal.lvns || []).map((l, i) => (
                            <span key={i} className="mp-tag" style={{ color: '#fda4af', borderColor: 'rgba(244,63,94,0.4)' }}>
                              LVN Air Pocket ${l.price} ({l.ratio_to_mean}x)
                            </span>
                          ))}
                        </div>
                      )}

                      {(tpo?.anomalies || []).length > 0 && (
                        <AnomalyReasonsPanel
                          anomalies={tpo.anomalies}
                          activeRowIdx={null}
                          testId="composite-anomaly-reasons-panel"
                          headerSuffix=" — click to inspect on 30m TPO"
                          onSelect={(anom) => {
                            setDetailView('TPO_30M');
                            setTimeout(() => handleAuctionInspect('ANOMALY', anom), 60);
                          }}
                        />
                      )}
                    </div>
                  ) : !tpo ? (
                    <div style={{ padding: '2rem', color: '#94a3b8', fontFamily: 'monospace' }}>
                      30m TPO intraday profile unavailable for {activeTicker} right now. Switch to Composite Volume Profile view above.
                    </div>
                  ) : (
                    <div style={{ display: 'flex', flexDirection: 'column', gap: '0.85rem' }}>
                      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.5rem' }}>
                        <div style={{ display: 'flex', gap: '0.4rem', flexWrap: 'wrap', alignItems: 'center' }}>
                          {hasMultiSess && (
                            <>
                              <button
                                type="button"
                                className={`mp-pill ${tpoSubView === 'MULTI_5D' ? 'active' : ''}`}
                                onClick={() => setTpoSubView('MULTI_5D')}
                              >
                                🗓️ 5-Day Side-by-Side TPO
                              </button>
                              <button
                                type="button"
                                className={`mp-pill ${tpoSubView === 'LATEST_SESSION' ? 'active' : ''}`}
                                onClick={() => setTpoSubView('LATEST_SESSION')}
                              >
                                🔍 Latest Session Detail
                              </button>
                            </>
                          )}
                          <button
                            type="button"
                            className={`mp-pill ${tpoSubView === 'EXPANDED_LATEST' ? 'active' : ''}`}
                            onClick={() => setTpoSubView('EXPANDED_LATEST')}
                          >
                            ↔️ Expand Latest Session (Split TPO)
                          </button>
                          {tpo.is_live_session && (
                            <span
                              className="mp-tag"
                              data-testid="tpo-live-session-badge"
                              style={{
                                color: '#34d399',
                                borderColor: 'rgba(16,185,129,0.55)',
                                background: 'rgba(16,185,129,0.16)',
                                fontWeight: 800,
                              }}
                              title={`Live developing RTH session (${tpo.date}) — currently in Period ${tpo.developing_period || ''}`}
                            >
                              ● LIVE SESSION ({tpo.date?.slice(5)} · Period {tpo.developing_period || (tpo.tpo_periods?.slice(-1)[0]?.letter ?? 'A')})
                            </span>
                          )}
                          <span className="mp-tag" style={{ color: '#fde68a' }}>{tpo.day_type?.replace(/_/g, ' ')}</span>
                          {tpo.open_type && (() => {
                            const otSt = getOpenTypeStyle(tpo.open_type, tpo.open_type_detail);
                            const otDet = tpo.open_type_detail;
                            const showConv = ['OPEN_DRIVE', 'OPEN_TEST_DRIVE', 'OPEN_REJECTION_REVERSE'].includes(tpo.open_type) && otDet?.conviction;
                            return (
                              <button
                                type="button"
                                data-testid="tpo-header-open-type-badge"
                                className="mp-tag"
                                onClick={() => handleAuctionInspect('OPEN_TYPE', tpo)}
                                title={otDet ? `${otDet.reason} — Click for Dalton playbook` : 'Click to inspect Opening Type'}
                                style={{
                                  color: otSt.color,
                                  borderColor: otSt.border,
                                  background: otSt.bg,
                                  fontWeight: 800,
                                  cursor: 'pointer',
                                }}
                              >
                                {otSt.icon} {otSt.label}{showConv ? ` (${otDet.conviction})` : ''}
                              </button>
                            );
                          })()}
                          {tpo.participant_control?.control_state && (
                            <span
                              className="mp-tag"
                              data-testid="tpo-header-control-badge"
                              title={tpo.participant_control.playbook_hint || tpo.participant_control.control_label}
                              style={{
                                color:
                                  tpo.participant_control.control_state === 'OTF_BUYERS'
                                    ? '#34d399'
                                    : tpo.participant_control.control_state === 'OTF_SELLERS'
                                    ? '#fda4af'
                                    : tpo.participant_control.control_state === 'OTF_TRANSITION'
                                    ? '#67e8f9'
                                    : '#cbd5e1',
                                borderColor:
                                  tpo.participant_control.control_state === 'OTF_BUYERS'
                                    ? 'rgba(16,185,129,0.5)'
                                    : tpo.participant_control.control_state === 'OTF_SELLERS'
                                    ? 'rgba(244,63,94,0.5)'
                                    : tpo.participant_control.control_state === 'OTF_TRANSITION'
                                    ? 'rgba(34,211,238,0.5)'
                                    : 'rgba(148,163,184,0.45)',
                                background:
                                  tpo.participant_control.control_state === 'OTF_BUYERS'
                                    ? 'rgba(16,185,129,0.14)'
                                    : tpo.participant_control.control_state === 'OTF_SELLERS'
                                    ? 'rgba(244,63,94,0.14)'
                                    : 'rgba(148,163,184,0.1)',
                              }}
                            >
                              {tpo.participant_control.control_state === 'OTF_BUYERS' || tpo.participant_control.control_state === 'OTF_SELLERS'
                                ? `🏛️ ${tpo.participant_control.control_label} (${tpo.participant_control.otf_confidence}%)`
                                : tpo.participant_control.control_state === 'OTF_TRANSITION'
                                ? '⚡ OTF Transition (Streak Broken)'
                                : `⚖️ Day Traders / Rotational (${tpo.participant_control.otf_confidence}%)`}
                            </span>
                          )}
                          {(tpo.participant_control?.otf_direction === 'UP' || tpo.participant_control?.otf_direction === 'DOWN') && (
                            <span
                              className="mp-tag"
                              style={{
                                color: tpo.participant_control.otf_direction === 'UP' ? '#6ee7b7' : '#fda4af',
                                borderColor: tpo.participant_control.otf_direction === 'UP' ? 'rgba(16,185,129,0.45)' : 'rgba(244,63,94,0.45)',
                              }}
                            >
                              OTF {tpo.participant_control.otf_direction} · {tpo.participant_control.otf_streak_span}
                              {tpo.participant_control.otf_invalidation_price != null
                                ? ` (Inv $${Number(tpo.participant_control.otf_invalidation_price).toFixed(2)})`
                                : ''}
                            </span>
                          )}
                          {tpo.eighty_pct_rule !== 'NONE' && (
                            <span className="mp-tag" style={{ color: '#34d399', borderColor: 'rgba(16,185,129,0.5)' }}>
                              80% RULE {tpo.eighty_pct_rule.replace('_', ' ')}
                            </span>
                          )}
                        </div>
                        <div style={{ display: 'flex', alignItems: 'center', gap: '0.45rem', flexWrap: 'wrap' }}>
                          <span
                            className="mp-tag"
                            style={{ color: '#7dd3fc', borderColor: 'rgba(56,189,248,0.35)' }}
                            title={`Adaptive ATR + Price-Tier Scale: ${
                              tpoSubView === 'MULTI_5D' && multiSess?.tick_basis
                                ? multiSess.tick_basis
                                : tpo.tpo_tick_basis || 'Auto ATR'
                            }`}
                          >
                            📏 Tick $
                            {Number(
                              (tpoSubView === 'MULTI_5D' && multiSess?.tick_size) || tpo.tpo_tick_size || 0
                            ).toFixed(2)}{' '}
                            ·{' '}
                            {tpoSubView === 'MULTI_5D' && multiSess?.prices?.length
                              ? `${multiSess.prices.length} rows`
                              : `${(tpo.tpo_rows || []).length} rows`}{' '}
                            ({(tpoSubView === 'MULTI_5D' && multiSess?.tick_basis) || tpo.tpo_tick_basis || 'Auto ATR'})
                          </span>
                          <div style={{ display: 'inline-flex', gap: '3px', alignItems: 'center' }} data-testid="tpo-tick-scale-controls">
                            {[
                              { mult: 0.5, label: 'Fine 0.5x', tid: 'tpo-tick-fine' },
                              { mult: 1.0, label: 'Auto ATR', tid: 'tpo-tick-auto' },
                              { mult: 2.0, label: 'Coarse 2x', tid: 'tpo-tick-coarse' },
                            ].map((opt) => {
                              const isAct = Math.abs(tpoTickMult - opt.mult) < 0.05;
                              return (
                                <button
                                  key={opt.mult}
                                  type="button"
                                  data-testid={opt.tid}
                                  disabled={tickScaling}
                                  onClick={() => handleTickScaleChange(opt.mult)}
                                  className={`mp-pill ${isAct ? 'active' : ''}`}
                                  style={{ fontSize: '0.62rem', padding: '0.14rem 0.42rem' }}
                                >
                                  {tickScaling && isAct ? `⏳ ${opt.label}` : opt.label}
                                </button>
                              );
                            })}
                          </div>
                          <span style={{ fontSize: '0.7rem', fontFamily: 'monospace', color: '#94a3b8' }}>
                            TPO POC ${tpo.tpo_poc} vs Vol POC ${tpo.vol_poc}
                          </span>
                          <button
                            type="button"
                            className={`mp-pill ${isFullChart ? 'active' : ''}`}
                            onClick={() => setIsFullChart((v) => !v)}
                            style={{ fontSize: '0.64rem', padding: '0.16rem 0.48rem', display: 'inline-flex', alignItems: 'center', gap: '4px' }}
                            title="Expand TPO chart to full viewport (Esc to exit)"
                          >
                            {isFullChart ? <><Minimize2 size={12} /> Exit Full</> : <><Maximize2 size={12} /> Full Chart</>}
                          </button>
                        </div>
                      </div>

                      <ApproachingAvwapBanner
                        approaching={detailData?.avwap_suite?.approaching_avwaps || tpo?.approaching_avwaps}
                        onInspect={(av) =>
                          handleAuctionInspect(
                            av.key === 'session_vwap' ? 'VWAP' : av.key === 'wtd_avwap' ? 'WTD_AVWAP' : 'AVWAP_ANCHOR',
                            av
                          )
                        }
                      />

                      {auctionCallout && (
                        <div
                          className={`tpo-auction-callout ${
                            auctionCallout.status === 'FINISHED'
                              ? 'tpo-auction-callout-fin'
                              : auctionCallout.status === 'INFO'
                              ? 'tpo-auction-callout-info'
                              : ''
                          }`}
                        >
                          <div style={{ display: 'flex', flexDirection: 'column', gap: '3px', fontSize: '0.71rem' }}>
                            <div style={{ display: 'flex', alignItems: 'center', gap: '6px', flexWrap: 'wrap' }}>
                              <strong
                                style={{
                                  color:
                                    auctionCallout.status === 'FINISHED'
                                      ? '#34d399'
                                      : auctionCallout.status === 'INFO'
                                      ? '#7dd3fc'
                                      : '#fda4af',
                                }}
                              >
                                {auctionCallout.title
                                  ? auctionCallout.title
                                  : auctionCallout.kind === 'HIGH'
                                  ? auctionCallout.status === 'FINISHED'
                                    ? '✓ FINISHED HIGH AUCTION'
                                    : '⚠ UNFINISHED HIGH AUCTION'
                                  : auctionCallout.kind === 'LOW'
                                  ? auctionCallout.status === 'FINISHED'
                                    ? '✓ FINISHED LOW AUCTION'
                                    : '⚠ UNFINISHED LOW AUCTION'
                                  : auctionCallout.kind === 'HALFBACK'
                                  ? '┄ SESSION HALF-BACK EQUILIBRIUM'
                                  : auctionCallout.kind === 'WEEK_HIGH'
                                  ? '📐 CURRENT WEEK HIGH'
                                  : '📐 CURRENT WEEK LOW'}
                              </strong>
                              <span style={{ color: '#e2e8f0', fontWeight: 800 }}>
                                {auctionCallout.date} {auctionCallout.price != null ? `@ $${Number(auctionCallout.price).toFixed(2)}` : ''}
                              </span>
                              {auctionCallout.poor && (
                                <span className="tpo-marker-chip" style={{ background: 'rgba(244,63,94,0.22)', color: '#fda4af' }}>
                                  POOR
                                </span>
                              )}
                              {auctionCallout.weak && (
                                <span className="tpo-marker-chip" style={{ background: 'rgba(251,146,60,0.22)', color: '#fdba74' }}>
                                  WEAK{auctionCallout.weakRef ? ` (${auctionCallout.weakRef})` : ''}
                                </span>
                              )}
                              {auctionCallout.evidenceTag && (
                                <span className="tpo-anom-evidence">{auctionCallout.evidenceTag}</span>
                              )}
                            </div>
                            <div style={{ color: '#cbd5e1', fontSize: '0.68rem', display: 'flex', flexDirection: 'column', gap: '3px' }}>
                              {auctionCallout.whyAnomaly ? (
                                <>
                                  <div>
                                    <strong style={{ color: '#fdba74' }}>🔍 Why it&apos;s an anomaly:</strong> {auctionCallout.whyAnomaly}
                                  </div>
                                  {auctionCallout.auctionImplication && (
                                    <div>
                                      <strong style={{ color: '#7dd3fc' }}>🎯 Auction Implication:</strong> {auctionCallout.auctionImplication}
                                    </div>
                                  )}
                                </>
                              ) : (
                                <>
                                  {auctionCallout.reason}
                                  {auctionCallout.status === 'UNFINISHED' &&
                                    ' — AMT Rule: lack of excess rejection raises odds of a subsequent revisit/repair probe through this extreme.'}
                                  {auctionCallout.status === 'FINISHED' &&
                                    ' — AMT Rule: clear excess/tapered volume confirms auction completion and structural invalidation defense.'}
                                </>
                              )}
                            </div>
                          </div>

                          <div style={{ display: 'flex', alignItems: 'center', gap: '6px', flexShrink: 0 }}>
                            {auctionCallout.isLatest && tpoSubView !== 'EXPANDED_LATEST' && (
                              <button
                                type="button"
                                className="tpo-marker-chip tpo-btn-chip"
                                onClick={() => setTpoSubView('EXPANDED_LATEST')}
                                style={{ background: 'rgba(56,189,248,0.2)', color: '#7dd3fc', borderColor: 'rgba(56,189,248,0.5)' }}
                              >
                                ↔️ Open in Split TPO
                              </button>
                            )}
                            <button
                              type="button"
                              onClick={() => setAuctionCallout(null)}
                              style={{
                                background: 'transparent',
                                border: '1px solid rgba(148,163,184,0.35)',
                                color: '#94a3b8',
                                borderRadius: '4px',
                                padding: '1px 6px',
                                fontSize: '0.68rem',
                                cursor: 'pointer',
                              }}
                              title="Dismiss callout"
                            >
                              ✕
                            </button>
                          </div>
                        </div>
                      )}

                      {tpoSubView === 'EXPANDED_LATEST' ? (
                        <div style={{ display: 'flex', flexDirection: 'column', gap: '0.35rem' }}>
                          <TpoWallBoundaryBar
                            side="CALL"
                            wallMeta={detailData?.options_data || tpo?.options_walls}
                            spotPrice={detailData?.summary?.price}
                            rangeHigh={tpo?.high}
                            rangeLow={tpo?.low}
                            onInspect={(k) => handleAuctionInspect(k)}
                          />
                          <ExpandedLatestSessionTpoChart
                            tpo={tpo}
                            onCollapse={hasMultiSess ? () => setTpoSubView('MULTI_5D') : null}
                            onInspectLevel={(kind, extra) => handleAuctionInspect(kind, extra)}
                            focusedKind={auctionCallout?.isLatest ? auctionCallout.kind : null}
                            focusedRowIdx={auctionCallout?.isLatest ? auctionCallout.rowIdx : null}
                          />
                          <TpoWallBoundaryBar
                            side="PUT"
                            wallMeta={detailData?.options_data || tpo?.options_walls}
                            spotPrice={detailData?.summary?.price}
                            rangeHigh={tpo?.high}
                            rangeLow={tpo?.low}
                            onInspect={(k) => handleAuctionInspect(k)}
                          />
                        </div>
                      ) : tpoSubView === 'MULTI_5D' && hasMultiSess ? (
                        <div style={{ display: 'flex', flexDirection: 'column', gap: '0.35rem' }}>
                          <TpoWallBoundaryBar
                            side="CALL"
                            wallMeta={detailData?.options_data || multiSess?.options_walls || tpo?.options_walls}
                            spotPrice={detailData?.summary?.price}
                            rangeHigh={multiSess?.prices?.[0]}
                            rangeLow={multiSess?.prices?.[multiSess.prices.length - 1]}
                            onInspect={(k) => handleAuctionInspect(k)}
                          />
                          <div className="tpo-multi-scroll">
                          <div
                            className="tpo-multi-header"
                            style={{
                              gridTemplateColumns: `88px repeat(${multiSess.sessions.length}, minmax(145px, 1fr))`,
                            }}
                          >
                            <div style={{ color: '#64748b', textAlign: 'right' }}>PRICE / WK</div>
                            {multiSess.sessions.map((sess, sIdx) => {
                              const isLatestCol = sIdx === multiSess.sessions.length - 1;
                              return (
                                <div key={sIdx} style={{ display: 'flex', flexDirection: 'column', gap: '2px', borderLeft: '1px solid rgba(148,163,184,0.16)', paddingLeft: '6px' }}>
                                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '4px', flexWrap: 'wrap' }}>
                                    <strong style={{ color: '#7dd3fc' }}>{sess.date.slice(5)}</strong>
                                    {isLatestCol && multiSess.live_price != null && (
                                      <span
                                        data-testid="tpo-multi-live-chip"
                                        style={{
                                          fontSize: '0.58rem',
                                          fontWeight: 900,
                                          padding: '0 4px',
                                          borderRadius: '4px',
                                          background: (multiSess.live_change_pct ?? 0) >= 0 ? 'rgba(16,185,129,0.22)' : 'rgba(244,63,94,0.22)',
                                          color: (multiSess.live_change_pct ?? 0) >= 0 ? '#34d399' : '#fda4af',
                                          border: `1px solid ${(multiSess.live_change_pct ?? 0) >= 0 ? 'rgba(16,185,129,0.5)' : 'rgba(244,63,94,0.5)'}`,
                                        }}
                                        title={`Real-time ${multiSess.live_price_session || 'LIVE'} price in TPO ${multiSess.current_tpo_letter || '-'}`}
                                      >
                                        ● ${Number(multiSess.live_price).toFixed(2)}{multiSess.current_tpo_letter ? ` · ${multiSess.current_tpo_letter}` : ''}
                                      </span>
                                    )}
                                    {isLatestCol ? (
                                      <button
                                        type="button"
                                        onClick={() => setTpoSubView('EXPANDED_LATEST')}
                                        style={{
                                          background: 'rgba(56,189,248,0.18)',
                                          border: '1px solid rgba(56,189,248,0.45)',
                                          color: '#7dd3fc',
                                          borderRadius: '4px',
                                          padding: '0 5px',
                                          fontSize: '0.6rem',
                                          fontWeight: 800,
                                          cursor: 'pointer',
                                        }}
                                        title="Expand latest session into split A-M TPO columns with per-TPO POC & Half-Back"
                                      >
                                        ↔️ Expand
                                      </button>
                                    ) : (
                                      <span style={{ color: sess.va_vs_prev.includes('HIGHER') ? '#34d399' : sess.va_vs_prev.includes('LOWER') ? '#fb7185' : '#94a3b8', fontSize: '0.6rem' }}>
                                        {sess.va_vs_prev}
                                      </span>
                                    )}
                                  </div>
                                  <div style={{ fontSize: '0.59rem', color: '#fbbf24', display: 'flex', flexWrap: 'wrap', gap: '3px' }}>
                                    <span>POC ${sess.tpo_poc}</span>
                                    {sess.control_short && (
                                      <span
                                        style={{
                                          color:
                                            sess.control_state === 'OTF_BUYERS'
                                              ? '#34d399'
                                              : sess.control_state === 'OTF_SELLERS'
                                              ? '#fda4af'
                                              : sess.control_state === 'OTF_TRANSITION'
                                              ? '#67e8f9'
                                              : '#cbd5e1',
                                          fontWeight: 800,
                                        }}
                                        title={`Control: ${sess.control_short} (${sess.otf_confidence ?? '-'}%) · RF ${sess.rotation_factor ?? 0}`}
                                      >
                                        • {sess.control_short}
                                      </span>
                                    )}
                                    {sess.poor_high && <span style={{ color: '#fda4af' }}>• PH</span>}
                                    {sess.weak_high && <span style={{ color: '#fdba74' }}>• WH</span>}
                                    {sess.poor_low && <span style={{ color: '#fda4af' }}>• PL</span>}
                                    {sess.weak_low && <span style={{ color: '#fdba74' }}>• WL</span>}
                                  </div>
                                  <div style={{ fontSize: '0.57rem', display: 'flex', gap: '4px', color: '#94a3b8', flexWrap: 'wrap', alignItems: 'center' }}>
                                    {sess.open_type && (() => {
                                      const otSt = getOpenTypeStyle(sess.open_type, sess.open_type_detail);
                                      return (
                                        <button
                                          type="button"
                                          data-testid={`tpo-multi-open-type-${sIdx}`}
                                          onClick={() => handleAuctionInspect('OPEN_TYPE', sess)}
                                          title={sess.open_type_detail ? `${otSt.label} (${sess.open_type_detail.conviction}) · ${sess.open_type_detail.reason}` : otSt.label}
                                          style={{
                                            fontSize: '0.55rem',
                                            fontWeight: 800,
                                            padding: '0 4px',
                                            borderRadius: '4px',
                                            cursor: 'pointer',
                                            color: otSt.color,
                                            background: otSt.bg,
                                            border: `1px solid ${otSt.border}`,
                                          }}
                                        >
                                          {otSt.icon} {otSt.short}
                                        </button>
                                      );
                                    })()}
                                    <button
                                      type="button"
                                      onClick={() => handleAuctionInspect('HIGH', sess)}
                                      className={sess.high_auction_status === 'FINISHED' ? 'tpo-auction-badge-fin' : 'tpo-auction-badge-unfin'}
                                      style={{ fontSize: '0.56rem', padding: '0 4px' }}
                                      title="Click to inspect High Auction status & price"
                                    >
                                      H:{sess.high_auction_status === 'FINISHED' ? 'FIN' : 'UNF'}
                                    </button>
                                    <button
                                      type="button"
                                      onClick={() => handleAuctionInspect('LOW', sess)}
                                      className={sess.low_auction_status === 'FINISHED' ? 'tpo-auction-badge-fin' : 'tpo-auction-badge-unfin'}
                                      style={{ fontSize: '0.56rem', padding: '0 4px' }}
                                      title="Click to inspect Low Auction status & price"
                                    >
                                      L:{sess.low_auction_status === 'FINISHED' ? 'FIN' : 'UNF'}
                                    </button>
                                    {sess.session_halfback != null && (
                                      <button
                                        type="button"
                                        onClick={() => handleAuctionInspect('HALFBACK', sess)}
                                        className="tpo-marker-chip tpo-btn-chip"
                                        style={{ color: '#e879f9', background: 'rgba(217,70,239,0.12)', fontSize: '0.56rem', padding: '0 4px' }}
                                      >
                                        ½:${sess.session_halfback}
                                      </button>
                                    )}
                                    {sess.session_vwap != null && (
                                      <button
                                        type="button"
                                        onClick={() => handleAuctionInspect('VWAP', sess)}
                                        className="tpo-marker-chip tpo-btn-chip"
                                        style={{ color: '#5eead4', background: 'rgba(20,184,166,0.14)', fontSize: '0.56rem', padding: '0 4px' }}
                                      >
                                        V:${sess.session_vwap}
                                      </button>
                                    )}
                                  </div>
                                </div>
                              );
                            })}
                          </div>

                          <div ref={multiBodyRef} style={{ position: 'relative', minWidth: 'max-content' }}>
                          <MultiSessionVwapOverlay containerRef={multiBodyRef} multiSess={multiSess} />
                          {multiSess.live_price != null && multiSess.live_price_position === 'ABOVE_RANGE' && (
                            <div className="tpo-live-out-banner tpo-live-out-above" data-testid="tpo-multi-live-banner">
                              ▲ {multiSess.live_price_session === 'PREMARKET' ? 'PREMARKET' : multiSess.live_price_session === 'AFTERHOURS' ? 'AFTER-HOURS' : 'LIVE'} PRICE ${Number(multiSess.live_price).toFixed(2)}
                              {multiSess.live_change_pct != null ? ` (${multiSess.live_change_pct >= 0 ? '+' : ''}${Number(multiSess.live_change_pct).toFixed(2)}%)` : ''} — ABOVE 5D TPO GRID (Latest TPO {multiSess.current_tpo_letter || '-'})
                            </div>
                          )}
                          {(multiSess.prices || []).map((pVal, rIdx) => {
                            const pStep = multiSess.prices.length > 1 ? Math.abs(multiSess.prices[0] - multiSess.prices[1]) : 0.25;
                            const wallMeta = detailData?.options_data || multiSess?.options_walls || tpo?.options_walls || {};
                            const cwThick = Number(wallMeta.call_wall_thickness || 2);
                            const pwThick = Number(wallMeta.put_wall_thickness || 2);
                            const isLiveRow = multiSess.live_price_row_idx === rIdx;
                            const isWkHi = multiSess.week_high != null && Math.abs(pVal - multiSess.week_high) <= pStep * 0.55;
                            const isWkLo = multiSess.week_low != null && Math.abs(pVal - multiSess.week_low) <= pStep * 0.55;
                            const isCwRow = multiSess.call_wall != null && Math.abs(pVal - multiSess.call_wall) <= pStep * 0.55;
                            const isPwRow = multiSess.put_wall != null && Math.abs(pVal - multiSess.put_wall) <= pStep * 0.55;
                            const isWtdRow = multiSess.wtd_avwap != null && Math.abs(pVal - multiSess.wtd_avwap) <= pStep * 0.55;
                            return (
                              <div
                                key={rIdx}
                                className={`tpo-multi-row ${isLiveRow ? 'tpo-multi-row-live' : ''}`}
                                style={{
                                  gridTemplateColumns: `96px repeat(${multiSess.sessions.length}, minmax(145px, 1fr))`,
                                  borderTop: isCwRow ? `${cwThick}px solid #10b981` : undefined,
                                  borderBottom: isPwRow ? `${pwThick}px solid #f43f5e` : undefined,
                                }}
                              >
                                <span style={{ color: isLiveRow ? '#34d399' : isCwRow ? '#34d399' : isPwRow ? '#fda4af' : isWkHi || isWkLo ? '#38bdf8' : '#94a3b8', textAlign: 'right', fontWeight: isLiveRow ? 900 : 700, display: 'flex', justifyContent: 'flex-end', gap: '3px', alignItems: 'center' }}>
                                  {isLiveRow && (
                                    <span className="tpo-live-badge" data-testid="tpo-multi-row-live-tag" title={`Live Price $${Number(multiSess.live_price).toFixed(2)}`}>
                                      LIVE
                                    </span>
                                  )}
                                  {isCwRow && (
                                    <button
                                      type="button"
                                      onClick={() => handleAuctionInspect('CALL_WALL')}
                                      title={wallMeta.call_wall_gamma_reason || ''}
                                      style={{ fontSize: '0.52rem', background: 'rgba(16,185,129,0.25)', color: '#34d399', padding: '0 3px', borderRadius: '3px', border: 'none', cursor: 'pointer', fontWeight: 900 }}
                                    >
                                      CW·{wallMeta.call_wall_tier?.slice(0, 3) || 'RES'}
                                    </button>
                                  )}
                                  {isPwRow && (
                                    <button
                                      type="button"
                                      onClick={() => handleAuctionInspect('PUT_WALL')}
                                      title={wallMeta.put_wall_gamma_reason || ''}
                                      style={{ fontSize: '0.52rem', background: 'rgba(244,63,94,0.25)', color: '#fda4af', padding: '0 3px', borderRadius: '3px', border: 'none', cursor: 'pointer', fontWeight: 900 }}
                                    >
                                      PW·{wallMeta.put_wall_tier?.slice(0, 3) || 'SUP'}
                                    </button>
                                  )}
                                  {isWtdRow && <span style={{ fontSize: '0.52rem', background: 'rgba(129,140,248,0.22)', color: '#a5b4fc', padding: '0 3px', borderRadius: '3px' }}>WTD</span>}
                                  {isWkHi && <span style={{ fontSize: '0.54rem', background: 'rgba(56,189,248,0.22)', padding: '0 3px', borderRadius: '3px' }}>WH</span>}
                                  {isWkLo && <span style={{ fontSize: '0.54rem', background: 'rgba(56,189,248,0.22)', padding: '0 3px', borderRadius: '3px' }}>WL</span>}
                                  ${Number(pVal).toFixed(2)}
                                </span>
                                {multiSess.sessions.map((sess, cIdx) => {
                                  const cell = sess.cells[rIdx] || {};
                                  const bg = cell.is_anomaly
                                    ? 'rgba(251, 146, 60, 0.2)'
                                    : cell.is_poc
                                    ? 'rgba(245, 158, 11, 0.22)'
                                    : cell.is_vwap
                                    ? 'rgba(20, 184, 166, 0.16)'
                                    : cell.is_halfback
                                    ? 'rgba(217, 70, 239, 0.16)'
                                    : cell.is_sp
                                    ? 'rgba(251, 191, 36, 0.14)'
                                    : cell.in_va
                                    ? 'rgba(56, 189, 248, 0.09)'
                                    : 'transparent';
                                  return (
                                    <div
                                      key={cIdx}
                                      className={`tpo-multi-cell ${cell.is_live_price ? 'tpo-cell-live-now' : ''}`}
                                      style={{
                                        background: bg,
                                        borderLeft: cell.is_ib ? '3px solid #38bdf8' : '1px solid rgba(148,163,184,0.1)',
                                        borderTop: cell.is_anomaly
                                          ? '1px dashed #fb923c'
                                          : cell.is_halfback
                                          ? '1px dashed rgba(232,121,249,0.65)'
                                          : undefined,
                                        borderBottom: cell.is_anomaly ? '1px dashed #fb923c' : undefined,
                                      }}
                                    >
                                      {(cell.letters || '').split('').map((ch, li) => (
                                        <span
                                          key={li}
                                          style={{
                                            color: TPO_LETTER_COLORS[ch] || '#cbd5e1',
                                            fontWeight: 800,
                                            fontSize: '0.68rem',
                                          }}
                                        >
                                          {ch}
                                        </span>
                                      ))}
                                      {cell.is_vwap && (
                                        <span style={{ fontSize: '0.52rem', fontWeight: 900, color: '#5eead4', marginLeft: '2px' }} title={`Session VWAP $${sess.session_vwap}`}>
                                          VW
                                        </span>
                                      )}
                                      {cell.is_anomaly && cell.anomaly_badge && (
                                        <button
                                          type="button"
                                          onClick={(e) => {
                                            e.stopPropagation();
                                            handleAuctionInspect('ANOMALY', {
                                              badge: cell.anomaly_badge,
                                              label: cell.anomaly_badge,
                                              price: cell.anomaly_price ?? pVal,
                                              evidence_tag: cell.anomaly_evidence || null,
                                              why_anomaly: cell.anomaly_why || cell.anomaly_detail || `Anomaly (${cell.anomaly_badge}) on ${sess.date}`,
                                              auction_implication: cell.anomaly_implication || null,
                                              detail: cell.anomaly_detail || `Anomaly (${cell.anomaly_badge}) on ${sess.date}`,
                                              type: cell.anomaly_type,
                                              row_idx: rIdx,
                                            });
                                          }}
                                          style={{
                                            marginLeft: cell.auction_marker ? '2px' : 'auto',
                                            fontSize: '0.54rem',
                                            fontWeight: 900,
                                            background: 'rgba(251,146,60,0.22)',
                                            border: '1px solid rgba(251,146,60,0.5)',
                                            borderRadius: '3px',
                                            color: '#fdba74',
                                            cursor: 'pointer',
                                            padding: '0 3px',
                                          }}
                                          title={cell.anomaly_detail || cell.anomaly_badge}
                                        >
                                          {cell.anomaly_type === 'LEDGE_ANOMALY' ? '▬' : cell.anomaly_type === 'SINGLE_PRINT' ? 'SP' : '⚡'}
                                        </button>
                                      )}
                                      {cell.auction_marker && (
                                        <button
                                          type="button"
                                          onClick={(e) => {
                                            e.stopPropagation();
                                            handleAuctionInspect(cell.is_session_high ? 'HIGH' : 'LOW', sess);
                                          }}
                                          style={{
                                            marginLeft: 'auto',
                                            fontSize: '0.56rem',
                                            fontWeight: 900,
                                            background: 'transparent',
                                            border: 'none',
                                            cursor: 'pointer',
                                            padding: '0 2px',
                                            color: cell.auction_marker.startsWith('FINISHED') ? '#34d399' : '#fda4af',
                                          }}
                                          title={`Inspect ${sess.date} ${cell.is_session_high ? 'High' : 'Low'} Auction`}
                                        >
                                          {cell.auction_marker.startsWith('FINISHED') ? '✓' : '⚠'}
                                        </button>
                                      )}
                                    </div>
                                  );
                                })}
                              </div>
                            );
                          })}
                          {multiSess.live_price != null && multiSess.live_price_position === 'BELOW_RANGE' && (
                            <div className="tpo-live-out-banner tpo-live-out-below" data-testid="tpo-multi-live-banner">
                              ▼ {multiSess.live_price_session === 'PREMARKET' ? 'PREMARKET' : multiSess.live_price_session === 'AFTERHOURS' ? 'AFTER-HOURS' : 'LIVE'} PRICE ${Number(multiSess.live_price).toFixed(2)}
                              {multiSess.live_change_pct != null ? ` (${multiSess.live_change_pct >= 0 ? '+' : ''}${Number(multiSess.live_change_pct).toFixed(2)}%)` : ''} — BELOW 5D TPO GRID (Latest TPO {multiSess.current_tpo_letter || '-'})
                            </div>
                          )}
                          </div>
                          </div>
                          <TpoWallBoundaryBar
                            side="PUT"
                            wallMeta={detailData?.options_data || multiSess?.options_walls || tpo?.options_walls}
                            spotPrice={detailData?.summary?.price}
                            rangeHigh={multiSess?.prices?.[0]}
                            rangeLow={multiSess?.prices?.[multiSess.prices.length - 1]}
                            onInspect={(k) => handleAuctionInspect(k)}
                          />
                        </div>
                      ) : (
                        /* Real A-M TPO Matrix (Latest Session Detail) */
                        <div style={{ display: 'flex', flexDirection: 'column', gap: '0.35rem' }}>
                          <TpoWallBoundaryBar
                            side="CALL"
                            wallMeta={detailData?.options_data || tpo?.options_walls}
                            spotPrice={detailData?.summary?.price}
                            rangeHigh={tpo?.high}
                            rangeLow={tpo?.low}
                            onInspect={(k) => handleAuctionInspect(k)}
                          />
                          <div className="tpo-matrix-wrap">
                          {(tpo.tpo_rows || []).map((row, idx) => {
                            const isFocused =
                              auctionCallout?.isLatest &&
                              ((auctionCallout.rowIdx != null && auctionCallout.rowIdx === idx) ||
                                (auctionCallout.kind === 'HIGH' && row.is_session_high) ||
                                (auctionCallout.kind === 'LOW' && row.is_session_low) ||
                                (auctionCallout.kind === 'HALFBACK' && row.is_halfback) ||
                                (auctionCallout.kind === 'VWAP' && row.is_session_vwap) ||
                                (auctionCallout.kind === 'WTD_AVWAP' && row.is_wtd_avwap) ||
                                (auctionCallout.kind === 'MAX_PAIN' && row.is_max_pain) ||
                                (auctionCallout.kind === 'CALL_WALL' && row.is_call_wall) ||
                                (auctionCallout.kind === 'PUT_WALL' && row.is_put_wall) ||
                                (auctionCallout.kind === 'WEEK_HIGH' && row.is_week_high) ||
                                (auctionCallout.kind === 'WEEK_LOW' && row.is_week_low));
                            const rowTag = row.is_session_high
                              ? 'HIGH'
                              : row.is_session_low
                              ? 'LOW'
                              : row.is_halfback
                              ? 'HALFBACK'
                              : row.is_session_vwap
                              ? 'VWAP'
                              : row.is_wtd_avwap
                              ? 'WTD_AVWAP'
                              : row.is_max_pain
                              ? 'MAX_PAIN'
                              : row.is_call_wall
                              ? 'CALL_WALL'
                              : row.is_put_wall
                              ? 'PUT_WALL'
                              : row.is_week_high
                              ? 'WEEK_HIGH'
                              : row.is_week_low
                              ? 'WEEK_LOW'
                              : undefined;
                            const rowCls = [
                              'tpo-row',
                              row.in_va ? 'tpo-row-va' : '',
                              row.is_poc ? 'tpo-row-poc' : '',
                              row.is_halfback ? 'tpo-row-halfback' : '',
                              row.is_session_vwap ? 'tpo-row-vwap' : '',
                              row.is_wtd_avwap ? 'tpo-row-wtd' : '',
                              row.is_call_wall ? 'tpo-row-call-wall' : '',
                              row.is_put_wall ? 'tpo-row-put-wall' : '',
                              row.is_single_print ? 'tpo-row-sp' : '',
                              row.is_anomaly ? 'tpo-row-anomaly' : '',
                              isFocused ? 'tpo-row-focused' : '',
                            ]
                              .filter(Boolean)
                              .join(' ');
                            const wallMeta = detailData?.options_data || tpo?.options_walls || {};
                            const cwThick = Number(wallMeta.call_wall_thickness || 2);
                            const pwThick = Number(wallMeta.put_wall_thickness || 2);
                            return (
                              <div
                                key={idx}
                                className={rowCls}
                                data-tpo-row={rowTag}
                                data-tpo-idx={idx}
                                style={{
                                  gridTemplateColumns: '74px 12px 1fr 185px',
                                  borderTopWidth: row.is_call_wall ? `${cwThick}px` : undefined,
                                  borderBottomWidth: row.is_put_wall ? `${pwThick}px` : undefined,
                                }}
                              >
                                <span className="tpo-price-lbl">${Number(row.price).toFixed(2)}</span>
                                <span
                                  className="tpo-ib-bar"
                                  title={row.is_ib ? 'Initial Balance (Periods A+B)' : ''}
                                  style={{ background: row.is_ib ? '#38bdf8' : 'transparent' }}
                                />
                                <div className="tpo-letters-track">
                                  {row.letters.split('').map((ch, li) => (
                                    <span
                                      key={li}
                                      className="tpo-letter-chip"
                                      style={{
                                        color: TPO_LETTER_COLORS[ch] || '#cbd5e1',
                                        background: row.is_single_print ? 'rgba(251, 191, 36, 0.2)' : 'transparent',
                                      }}
                                    >
                                      {ch}
                                    </span>
                                  ))}
                                </div>
                                <span style={{ display: 'flex', justifyContent: 'flex-end', gap: '4px', alignItems: 'center', fontSize: '0.64rem' }}>
                                  {row.is_session_high && (
                                    <button
                                      type="button"
                                      onClick={() => handleAuctionInspect('HIGH')}
                                      className={tpo.high_auction_status === 'FINISHED' ? 'tpo-auction-badge-fin' : 'tpo-auction-badge-unfin'}
                                      title={tpo.high_auction_reason || 'Click to inspect High Auction'}
                                    >
                                      {tpo.high_auction_status === 'FINISHED' ? '✓ FIN' : '⚠ UNF'}
                                    </button>
                                  )}
                                  {row.is_session_low && (
                                    <button
                                      type="button"
                                      onClick={() => handleAuctionInspect('LOW')}
                                      className={tpo.low_auction_status === 'FINISHED' ? 'tpo-auction-badge-fin' : 'tpo-auction-badge-unfin'}
                                      title={tpo.low_auction_reason || 'Click to inspect Low Auction'}
                                    >
                                      {tpo.low_auction_status === 'FINISHED' ? '✓ FIN' : '⚠ UNF'}
                                    </button>
                                  )}
                                  {(row.is_poor_high || row.is_poor_low) && (
                                    <button
                                      type="button"
                                      onClick={() => handleAuctionInspect(row.is_poor_high ? 'HIGH' : 'LOW')}
                                      className="tpo-marker-chip tpo-btn-chip"
                                      style={{ color: '#fda4af', background: 'rgba(244,63,94,0.18)' }}
                                    >
                                      POOR
                                    </button>
                                  )}
                                  {(row.is_weak_high || row.is_weak_low) && (
                                    <button
                                      type="button"
                                      onClick={() => handleAuctionInspect(row.is_weak_high ? 'HIGH' : 'LOW')}
                                      className="tpo-marker-chip tpo-btn-chip"
                                      style={{ color: '#fdba74', background: 'rgba(251,146,60,0.18)' }}
                                    >
                                      WEAK
                                    </button>
                                  )}
                                  {row.is_halfback && (
                                    <button
                                      type="button"
                                      onClick={() => handleAuctionInspect('HALFBACK')}
                                      className="tpo-marker-chip tpo-btn-chip"
                                      style={{ color: '#f0abfc', background: 'rgba(217,70,239,0.18)' }}
                                    >
                                      S-HB
                                    </button>
                                  )}
                                  {(row.is_week_high || row.is_week_low) && (
                                    <button
                                      type="button"
                                      onClick={() => handleAuctionInspect(row.is_week_high ? 'WEEK_HIGH' : 'WEEK_LOW')}
                                      className="tpo-marker-chip tpo-btn-chip"
                                      style={{ color: '#7dd3fc', background: 'rgba(56,189,248,0.18)' }}
                                    >
                                      {row.is_week_high ? 'WH' : 'WL'}
                                    </button>
                                  )}
                                  {row.is_anomaly && (
                                    <button
                                      type="button"
                                      onClick={() =>
                                        handleAuctionInspect(
                                          'ANOMALY',
                                          (tpo.anomalies || []).find((a) => a.row_idx === idx) || {
                                            type: row.anomaly_tag === 'LEDGE' ? 'LEDGE_ANOMALY' : 'TPO_ANOMALY',
                                            badge: row.anomaly_tag === 'LEDGE' ? '▬ LEDGE' : '⚡ ANOM',
                                            price: row.price,
                                            row_idx: idx,
                                            evidence_tag: row.anomaly_evidence || null,
                                            why_anomaly: row.anomaly_why || row.anomaly_detail || `Structural ${row.anomaly_tag === 'LEDGE' ? 'Flat Ledge' : 'TPO Pinch'} anomaly at $${row.price}.`,
                                            auction_implication: row.anomaly_implication || null,
                                            detail: row.anomaly_detail || `Structural ${row.anomaly_tag === 'LEDGE' ? 'Flat Ledge' : 'TPO Pinch'} anomaly at $${row.price}.`,
                                          }
                                        )
                                      }
                                      className="tpo-marker-chip tpo-btn-chip"
                                      style={{ color: '#fdba74', background: 'rgba(251,146,60,0.2)' }}
                                    >
                                      {row.anomaly_tag === 'LEDGE' ? 'LEDGE' : 'ANOM'}
                                    </button>
                                  )}
                                  {row.is_session_vwap && (
                                    <button
                                      type="button"
                                      onClick={() => handleAuctionInspect('VWAP')}
                                      className="tpo-marker-chip tpo-btn-chip"
                                      style={{ color: '#5eead4', background: 'rgba(20,184,166,0.2)' }}
                                    >
                                      VWAP
                                    </button>
                                  )}
                                  {row.is_call_wall && (
                                    <button
                                      type="button"
                                      onClick={() => handleAuctionInspect('CALL_WALL')}
                                      className="tpo-marker-chip tpo-btn-chip"
                                      style={{ color: '#34d399', background: 'rgba(16,185,129,0.22)' }}
                                      title={wallMeta.call_wall_gamma_reason || ''}
                                    >
                                      CW · {wallMeta.call_wall_tier?.slice(0, 3) || 'RES'}
                                    </button>
                                  )}
                                  {row.is_put_wall && (
                                    <button
                                      type="button"
                                      onClick={() => handleAuctionInspect('PUT_WALL')}
                                      className="tpo-marker-chip tpo-btn-chip"
                                      style={{ color: '#fda4af', background: 'rgba(244,63,94,0.22)' }}
                                      title={wallMeta.put_wall_gamma_reason || ''}
                                    >
                                      PW · {wallMeta.put_wall_tier?.slice(0, 3) || 'SUP'}
                                    </button>
                                  )}
                                  {(row.avwap_tags || []).map((avt) => (
                                    <button
                                      key={avt.key || avt.label}
                                      type="button"
                                      onClick={() => handleAuctionInspect('AVWAP_ANCHOR', avt)}
                                      className="tpo-marker-chip tpo-btn-chip"
                                      style={{
                                        color: avt.color || '#5eead4',
                                        background: avt.approaching_status ? 'rgba(45,212,191,0.24)' : 'rgba(56,189,248,0.16)',
                                      }}
                                      title={avt.reason || `${avt.label} $${avt.price}`}
                                    >
                                      {avt.approaching_status ? '⚡' : '📐'}{' '}
                                      {(avt.label || '').replace('63D ', '').replace(' Anchor', '').replace(' Bar', '')}
                                    </button>
                                  ))}
                                  <span style={{ color: row.is_poc ? '#fbbf24' : '#64748b' }}>
                                    {row.is_poc ? 'POC' : row.is_single_print ? 'SP' : row.count}
                                  </span>
                                </span>
                              </div>
                            );
                          })}
                          </div>
                          <TpoWallBoundaryBar
                            side="PUT"
                            wallMeta={detailData?.options_data || tpo?.options_walls}
                            spotPrice={detailData?.summary?.price}
                            rangeHigh={tpo?.high}
                            rangeLow={tpo?.low}
                            onInspect={(k) => handleAuctionInspect(k)}
                          />
                        </div>
                      )}

                      {/* Unified Profile Anomalies Locator + Why Each Is An Anomaly */}
                      <AnomalyReasonsPanel
                        anomalies={tpo.anomalies}
                        activeRowIdx={auctionCallout?.kind === 'ANOMALY' ? auctionCallout.rowIdx : null}
                        onSelect={(anom) => handleAuctionInspect('ANOMALY', anom)}
                        headerSuffix=" — click to focus chart row"
                      />

                      {/* 6-Session TPO Migration Strip */}
                      <div>
                        <div style={{ fontSize: '0.72rem', fontWeight: 800, color: '#94a3b8', fontFamily: 'monospace', marginBottom: '0.4rem' }}>
                          RECENT SESSIONS TPO VALUE AREA MIGRATION
                        </div>
                        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(125px, 1fr))', gap: '0.45rem' }}>
                          {(tpo.session_history || []).map((sh, i) => (
                            <div key={i} className="mp-tele-cell">
                              <div className="mp-tele-lbl">{sh.date} • {sh.va_vs_prev}</div>
                              <div className="mp-tele-val" style={{ fontSize: '0.73rem' }}>
                                VA ${sh.tpo_val}–${sh.tpo_vah}
                              </div>
                              <div style={{ fontSize: '0.67rem', color: '#fbbf24', fontFamily: 'monospace' }}>
                                POC ${sh.tpo_poc} {sh.poor_high ? '• PH' : ''} {sh.poor_low ? '• PL' : ''}
                              </div>
                            </div>
                          ))}
                        </div>
                      </div>
                    </div>
                  )}
                </div>

                {/* RIGHT EXECUTION PANEL */}
                {!isFullChart && (
                <div style={{ display: 'flex', flexDirection: 'column', gap: '0.9rem' }}>
                  {/* Trade Plan */}
                  {dSum?.trade_plan && (
                    <div className="mp-panel">
                      <div style={{ fontSize: '0.78rem', fontWeight: 900, color: '#38bdf8', fontFamily: 'monospace', marginBottom: '0.5rem' }}>
                        🎯 AUCTION EXECUTION PLAN ({dSum.bias})
                      </div>
                      <p style={{ fontSize: '0.78rem', color: '#cbd5e1', margin: '0 0 0.65rem 0', lineHeight: 1.45 }}>
                        {dSum.trade_plan.playbook_thesis}
                      </p>
                      <div className="mp-telemetry-grid" style={{ gridTemplateColumns: '1fr 1fr' }}>
                        <div className="mp-tele-cell">
                          <div className="mp-tele-lbl">Entry Zone</div>
                          <div className="mp-tele-val">{dSum.trade_plan.entry_zone}</div>
                        </div>
                        <div className="mp-tele-cell">
                          <div className="mp-tele-lbl">Invalidation Stop</div>
                          <div className="mp-tele-val" style={{ color: '#fb7185' }}>${dSum.trade_plan.invalidation_stop}</div>
                        </div>
                        <div className="mp-tele-cell">
                          <div className="mp-tele-lbl">Target 1 (R:R {dSum.trade_plan.risk_reward_ratio}x)</div>
                          <div className="mp-tele-val" style={{ color: '#34d399' }}>${dSum.trade_plan.target_1}</div>
                        </div>
                        <div className="mp-tele-cell">
                          <div className="mp-tele-lbl">Target 2 (Runner)</div>
                          <div className="mp-tele-val" style={{ color: '#10b981' }}>${dSum.trade_plan.target_2}</div>
                        </div>
                      </div>
                    </div>
                  )}

                  {/* TPO Diagnostics (when present) */}
                  {tpo && (
                    <div className="mp-panel">
                      {tpo.participant_control && (
                        <div
                          data-testid="otf-control-panel"
                          style={{
                            marginBottom: '0.75rem',
                            padding: '0.7rem 0.85rem',
                            borderRadius: '10px',
                            border: `1px solid ${
                              tpo.participant_control.control_state === 'OTF_BUYERS'
                                ? 'rgba(16,185,129,0.45)'
                                : tpo.participant_control.control_state === 'OTF_SELLERS'
                                ? 'rgba(244,63,94,0.45)'
                                : tpo.participant_control.control_state === 'OTF_TRANSITION'
                                ? 'rgba(34,211,238,0.45)'
                                : 'rgba(245,158,11,0.38)'
                            }`,
                            background: 'rgba(15, 23, 42, 0.72)',
                          }}
                        >
                          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '0.5rem', flexWrap: 'wrap', marginBottom: '0.35rem' }}>
                            <div style={{ fontSize: '0.72rem', fontWeight: 900, letterSpacing: '0.04em', color: '#e2e8f0' }}>
                              🏛️ WHO IS IN CONTROL TODAY? (OTF VS. DAY TRADERS)
                            </div>
                            <span
                              data-testid="mp-control-verdict-badge"
                              style={{
                                fontSize: '0.7rem',
                                fontWeight: 800,
                                padding: '2px 8px',
                                borderRadius: '6px',
                                color:
                                  tpo.participant_control.control_state === 'OTF_BUYERS'
                                    ? '#34d399'
                                    : tpo.participant_control.control_state === 'OTF_SELLERS'
                                    ? '#fda4af'
                                    : tpo.participant_control.control_state === 'OTF_TRANSITION'
                                    ? '#67e8f9'
                                    : '#fde68a',
                                background: 'rgba(2, 6, 23, 0.65)',
                                border: '1px solid rgba(255,255,255,0.12)',
                              }}
                            >
                              {tpo.participant_control.control_label} ({tpo.participant_control.otf_confidence}%)
                            </span>
                          </div>

                          {/* Live Phase & Sync Strip */}
                          <div
                            data-testid="mp-control-live-strip"
                            style={{
                              display: 'flex',
                              justifyContent: 'space-between',
                              alignItems: 'center',
                              flexWrap: 'wrap',
                              gap: '6px',
                              marginBottom: '0.45rem',
                              fontSize: '0.62rem',
                              color: '#94a3b8',
                            }}
                          >
                            <div style={{ display: 'flex', alignItems: 'center', gap: '6px', flexWrap: 'wrap' }}>
                              {(tpo.participant_control.is_live_session || tpo.is_live_session) && (
                                <span
                                  style={{
                                    color: '#34d399',
                                    fontWeight: 900,
                                    padding: '1px 6px',
                                    borderRadius: '4px',
                                    background: 'rgba(16,185,129,0.16)',
                                    border: '1px solid rgba(16,185,129,0.45)',
                                  }}
                                >
                                  ● LIVE RTH
                                </span>
                              )}
                              <span style={{ color: '#cbd5e1', fontWeight: 700 }}>
                                {tpo.participant_control.session_phase_label || 'Intraday Auction'}
                              </span>
                              {tpo.participant_control.session_progress_pct != null && (
                                <span>· {tpo.participant_control.session_progress_pct}% elapsed</span>
                              )}
                              {tpo.participant_control.updated_at_et && (
                                <span data-testid="mp-control-updated-at" style={{ fontFamily: 'monospace', color: '#7dd3fc' }}>
                                  · {tpo.participant_control.updated_at_et}
                                </span>
                              )}
                            </div>
                            <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
                              {liveAutoRefresh && (
                                <span style={{ fontFamily: 'monospace', color: '#64748b' }}>
                                  next {countdownSec}s
                                </span>
                              )}
                              <button
                                type="button"
                                data-testid="mp-control-refresh-now"
                                disabled={controlSyncing}
                                onClick={() => {
                                  refreshDetailSilent(activeTicker, tpoTickMult, true);
                                  setCountdownSec(isDetailLiveSession ? 20 : 45);
                                }}
                                className="mp-pill"
                                style={{ fontSize: '0.6rem', padding: '1px 6px', cursor: controlSyncing ? 'wait' : 'pointer' }}
                                title="Recalculate OTF vs. Day Traders now with latest live 1m/30m tape"
                              >
                                {controlSyncing ? '⏳ Sync' : '↻ Now'}
                              </button>
                            </div>
                          </div>

                          {/* 3-Way Control Tug-of-War Meter */}
                          {tpo.participant_control.otf_buy_pct != null && (
                            <div style={{ marginBottom: '0.55rem' }}>
                              <div
                                style={{
                                  display: 'flex',
                                  width: '100%',
                                  height: '7px',
                                  borderRadius: '999px',
                                  overflow: 'hidden',
                                  background: 'rgba(30,41,59,0.9)',
                                  gap: '1px',
                                }}
                              >
                                <div
                                  style={{
                                    width: `${tpo.participant_control.otf_buy_pct}%`,
                                    background: 'linear-gradient(90deg, #059669, #34d399)',
                                    transition: 'width 0.35s ease',
                                  }}
                                />
                                <div
                                  style={{
                                    width: `${tpo.participant_control.day_trader_pct}%`,
                                    background: 'linear-gradient(90deg, #d97706, #fbbf24)',
                                    transition: 'width 0.35s ease',
                                  }}
                                />
                                <div
                                  style={{
                                    width: `${tpo.participant_control.otf_sell_pct}%`,
                                    background: 'linear-gradient(90deg, #e11d48, #fda4af)',
                                    transition: 'width 0.35s ease',
                                  }}
                                />
                              </div>
                              <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.6rem', marginTop: '3px', fontFamily: 'monospace' }}>
                                <span style={{ color: '#34d399', fontWeight: 700 }}>OTF Buy {tpo.participant_control.otf_buy_pct}%</span>
                                <span style={{ color: '#fbbf24', fontWeight: 700 }}>Day Traders {tpo.participant_control.day_trader_pct}%</span>
                                <span style={{ color: '#fda4af', fontWeight: 700 }}>OTF Sell {tpo.participant_control.otf_sell_pct}%</span>
                              </div>
                            </div>
                          )}

                          {/* Intraday Period-by-Period Control Progression Timeline */}
                          {(tpo.participant_control.control_timeline || []).length > 0 && (
                            <div style={{ marginBottom: '0.55rem' }}>
                              <div style={{ fontSize: '0.6rem', fontWeight: 800, color: '#94a3b8', marginBottom: '4px', letterSpacing: '0.03em' }}>
                                INTRADAY CONTROL PROGRESSION (A → {tpo.participant_control.developing_period || 'NOW'})
                              </div>
                              <div data-testid="mp-control-timeline" style={{ display: 'flex', flexWrap: 'wrap', gap: '4px' }}>
                                {tpo.participant_control.control_timeline.map((stepItem) => {
                                  const stColor =
                                    stepItem.control_state === 'OTF_BUYERS'
                                      ? '#34d399'
                                      : stepItem.control_state === 'OTF_SELLERS'
                                      ? '#fda4af'
                                      : stepItem.control_state === 'OTF_TRANSITION'
                                      ? '#67e8f9'
                                      : '#fde68a';
                                  const stBg =
                                    stepItem.control_state === 'OTF_BUYERS'
                                      ? 'rgba(16,185,129,0.14)'
                                      : stepItem.control_state === 'OTF_SELLERS'
                                      ? 'rgba(244,63,94,0.14)'
                                      : stepItem.control_state === 'OTF_TRANSITION'
                                      ? 'rgba(34,211,238,0.14)'
                                      : 'rgba(245,158,11,0.12)';
                                  const arrow =
                                    stepItem.otf_step === 'OTF_UP'
                                      ? '▲'
                                      : stepItem.otf_step === 'OTF_DOWN'
                                      ? '▼'
                                      : '↔';
                                  return (
                                    <div
                                      key={stepItem.letter}
                                      title={`Period ${stepItem.letter} (${stepItem.time_label}) | Step: ${stepItem.otf_step} | RF Δ:${stepItem.rf_delta >= 0 ? '+' : ''}${stepItem.rf_delta} (Cum RF ${stepItem.rf_cum >= 0 ? '+' : ''}${stepItem.rf_cum}) | Close: $${stepItem.close} | Control: ${stepItem.control_short} (${stepItem.confidence}%)`}
                                      style={{
                                        display: 'inline-flex',
                                        alignItems: 'center',
                                        gap: '3px',
                                        padding: '2px 6px',
                                        borderRadius: '5px',
                                        fontSize: '0.61rem',
                                        fontFamily: 'monospace',
                                        fontWeight: 800,
                                        color: stColor,
                                        background: stBg,
                                        border: stepItem.is_developing
                                          ? `1.5px solid ${stColor}`
                                          : '1px solid rgba(148,163,184,0.22)',
                                      }}
                                    >
                                      <span>{stepItem.letter}</span>
                                      <span>{arrow}</span>
                                      <span style={{ opacity: 0.9 }}>
                                        {stepItem.control_state === 'OTF_BUYERS'
                                          ? 'BUY'
                                          : stepItem.control_state === 'OTF_SELLERS'
                                          ? 'SELL'
                                          : stepItem.control_state === 'OTF_TRANSITION'
                                          ? 'SHFT'
                                          : 'DT'}
                                      </span>
                                      <span style={{ fontSize: '0.56rem', color: '#94a3b8' }}>
                                        {stepItem.rf_cum >= 0 ? `+${stepItem.rf_cum}` : stepItem.rf_cum}
                                      </span>
                                      {stepItem.is_developing && (
                                        <span style={{ color: '#34d399', fontSize: '0.55rem' }}>●</span>
                                      )}
                                    </div>
                                  );
                                })}
                              </div>
                              {tpo.participant_control.control_shift_summary && (
                                <div style={{ fontSize: '0.63rem', color: '#7dd3fc', marginTop: '4px', lineHeight: 1.3 }}>
                                  ⟳ {tpo.participant_control.control_shift_summary}
                                </div>
                              )}
                            </div>
                          )}
                          <div className="mp-telemetry-grid" style={{ gridTemplateColumns: '1fr 1fr', marginBottom: '0.5rem' }}>
                            <div className="mp-tele-cell">
                              <div className="mp-tele-lbl">30m One-Timeframing</div>
                              <div className="mp-tele-val" style={{ fontSize: '0.7rem' }}>
                                {tpo.participant_control.otf_direction === 'UP' || tpo.participant_control.otf_direction === 'DOWN'
                                  ? `OTF ${tpo.participant_control.otf_direction} (${tpo.participant_control.otf_streak_periods}p: ${tpo.participant_control.otf_streak_span})`
                                  : tpo.participant_control.otf_direction?.replace(/_/g, ' ')}
                                {tpo.participant_control.otf_invalidation_price != null
                                  ? ` · Inv $${Number(tpo.participant_control.otf_invalidation_price).toFixed(2)}`
                                  : ''}
                              </div>
                            </div>
                            <div className="mp-tele-cell">
                              <div className="mp-tele-lbl">Rotation Factor (RF) & RVOL</div>
                              <div className="mp-tele-val" style={{ fontSize: '0.7rem' }}>
                                RF {tpo.participant_control.rotation_factor >= 0 ? `+${tpo.participant_control.rotation_factor}` : tpo.participant_control.rotation_factor}
                                {tpo.participant_control.session_rvol != null ? ` · RVOL ${tpo.participant_control.session_rvol}x` : ''}
                              </div>
                            </div>
                            <div className="mp-tele-cell">
                              <div className="mp-tele-lbl">Activity vs. Prev VA</div>
                              <div className="mp-tele-val" style={{ fontSize: '0.7rem' }}>
                                {(tpo.participant_control.activity_type || 'NEUTRAL_BALANCE').replace(/_/g, ' ')}
                              </div>
                            </div>
                            <div className="mp-tele-cell">
                              <div className="mp-tele-lbl">TPO Symmetry / ½B Cross</div>
                              <div className="mp-tele-val" style={{ fontSize: '0.7rem' }}>
                                {tpo.participant_control.tpos_above_poc}↑ / {tpo.participant_control.tpos_below_poc}↓ · {tpo.participant_control.halfback_crosses}× HB
                              </div>
                            </div>
                          </div>
                          {(tpo.participant_control.drivers || []).length > 0 && (
                            <div style={{ display: 'flex', flexWrap: 'wrap', gap: '4px', marginBottom: '0.4rem' }}>
                              {tpo.participant_control.drivers.map((drv, di) => (
                                <span
                                  key={di}
                                  style={{
                                    fontSize: '0.64rem',
                                    padding: '2px 6px',
                                    borderRadius: '4px',
                                    background: 'rgba(30, 41, 59, 0.9)',
                                    border: '1px solid rgba(148, 163, 184, 0.25)',
                                    color: '#cbd5e1',
                                  }}
                                >
                                  {drv}
                                </span>
                              ))}
                            </div>
                          )}
                          {tpo.participant_control.playbook_hint && (
                            <div style={{ fontSize: '0.7rem', color: '#94a3b8', lineHeight: 1.35 }}>
                              💡 {tpo.participant_control.playbook_hint}
                            </div>
                          )}
                        </div>
                      )}
                      <div style={{ fontSize: '0.76rem', fontWeight: 900, color: '#fbbf24', fontFamily: 'monospace', marginBottom: '0.5rem' }}>
                        ⚡ LIVE 30M TPO STRUCTURE & EXTENSIONS
                      </div>
                      <div className="mp-telemetry-grid" style={{ gridTemplateColumns: '1fr 1fr' }}>
                        <div className="mp-tele-cell">
                          <div className="mp-tele-lbl">Initial Balance (A+B)</div>
                          <div className="mp-tele-val">${tpo.ib_low}–${tpo.ib_high} ({tpo.ib_vs_atr}x ATR)</div>
                        </div>
                        <div className="mp-tele-cell">
                          <div className="mp-tele-lbl">IB Extensions (1.5x / 2x)</div>
                          <div className="mp-tele-val">${tpo.ib_ext_up_15} / ${tpo.ib_ext_up_20}</div>
                        </div>
                        <div className="mp-tele-cell">
                          <div className="mp-tele-lbl">Intraday POC Flow</div>
                          <div className="mp-tele-val">{tpo.intraday_poc_migration?.replace('_', ' ')}</div>
                        </div>
                        <div className="mp-tele-cell">
                          <div className="mp-tele-lbl">Tails & Poor Extremes</div>
                          <div className="mp-tele-val" style={{ fontSize: '0.7rem' }}>
                            {tpo.buying_tail ? 'BuyTail ' : ''}
                            {tpo.selling_tail ? 'SellTail ' : ''}
                            {tpo.poor_high ? 'PoorHi ' : ''}
                            {tpo.weak_high ? 'WeakHi ' : ''}
                            {tpo.poor_low ? 'PoorLo ' : ''}
                            {tpo.weak_low ? 'WeakLo' : ''}
                            {!tpo.buying_tail && !tpo.selling_tail && !tpo.poor_high && !tpo.poor_low && !tpo.weak_high && !tpo.weak_low ? 'Clean Auction' : ''}
                          </div>
                        </div>
                        <button
                          type="button"
                          className="mp-tele-cell"
                          style={{ textAlign: 'left', cursor: 'pointer' }}
                          onClick={() => handleAuctionInspect('HALFBACK')}
                          title="Click to highlight Session Half-Back"
                        >
                          <div className="mp-tele-lbl">Session Half-Back</div>
                          <div className="mp-tele-val" style={{ color: '#f0abfc' }}>
                            ${Number(tpo.session_halfback || 0).toFixed(2)}
                          </div>
                        </button>
                        <button
                          type="button"
                          className="mp-tele-cell"
                          style={{ textAlign: 'left', cursor: 'pointer' }}
                          onClick={() => handleAuctionInspect('WEEK_HIGH')}
                          title={tpo.prev_week_high ? `Prev Week: $${tpo.prev_week_low} – $${tpo.prev_week_high}` : 'Click to highlight Weekly High'}
                        >
                          <div className="mp-tele-lbl">Week High / Low</div>
                          <div className="mp-tele-val" style={{ color: '#7dd3fc', fontSize: '0.72rem' }}>
                            ${tpo.week_low ?? '-'} – ${tpo.week_high ?? '-'}
                          </div>
                        </button>
                        <button
                          type="button"
                          className="mp-tele-cell"
                          style={{ textAlign: 'left', cursor: 'pointer' }}
                          onClick={() => handleAuctionInspect('HIGH')}
                          title={tpo.high_auction_reason || 'Click to inspect High Auction'}
                        >
                          <div className="mp-tele-lbl">High Auction Status</div>
                          <div className="mp-tele-val" style={{ color: tpo.high_auction_status === 'FINISHED' ? '#34d399' : '#fda4af', fontSize: '0.71rem' }}>
                            {tpo.high_auction_status === 'FINISHED' ? '✓ FINISHED' : '⚠ UNFINISHED'}
                            {tpo.poor_high ? ' (POOR)' : tpo.weak_high ? ' (WEAK)' : ''}
                          </div>
                        </button>
                        <button
                          type="button"
                          className="mp-tele-cell"
                          style={{ textAlign: 'left', cursor: 'pointer' }}
                          onClick={() => handleAuctionInspect('LOW')}
                          title={tpo.low_auction_reason || 'Click to inspect Low Auction'}
                        >
                          <div className="mp-tele-lbl">Low Auction Status</div>
                          <div className="mp-tele-val" style={{ color: tpo.low_auction_status === 'FINISHED' ? '#34d399' : '#fda4af', fontSize: '0.71rem' }}>
                            {tpo.low_auction_status === 'FINISHED' ? '✓ FINISHED' : '⚠ UNFINISHED'}
                            {tpo.poor_low ? ' (POOR)' : tpo.weak_low ? ' (WEAK)' : ''}
                          </div>
                        </button>
                      </div>
                      {(tpo.naked_tpocs || []).length > 0 && (
                        <div style={{ marginTop: '0.55rem', display: 'flex', flexWrap: 'wrap', gap: '0.35rem' }}>
                          {tpo.naked_tpocs.map((nt, i) => (
                            <span key={i} className="mp-tag" style={{ color: '#f472b6' }}>
                              nTPO POC ${nt.price} ({nt.date}, {nt.dist_pct > 0 ? '+' : ''}{nt.dist_pct}%)
                            </span>
                          ))}
                        </div>
                      )}
                    </div>
                  )}

                  {/* Structural Level Strength (VAL / VAH / HVN) */}
                  {dSum?.level_strength && (
                    <div className="mp-panel">
                      <div style={{ fontSize: '0.76rem', fontWeight: 900, color: '#cbd5e1', fontFamily: 'monospace', marginBottom: '0.5rem' }}>
                        🛡️ STRUCTURAL LEVEL STRENGTH (VAL / VAH / HVN)
                      </div>
                      <div className="mp-strength-card-grid">
                        {[
                          { label: 'VAL (Support Floor)', st: dSum.level_strength.val },
                          { label: 'VAH (Upper Boundary)', st: dSum.level_strength.vah },
                          { label: 'Top HVN (Volume Node)', st: dSum.level_strength.hvn },
                        ].map(({ label, st }) => {
                          if (!st) return null;
                          const tCol = strengthTierColor(st.tier);
                          return (
                            <div key={label} className="mp-strength-row" style={{ borderLeft: `3px solid ${tCol}` }}>
                              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '0.4rem', fontFamily: 'monospace' }}>
                                <span style={{ fontSize: '0.71rem', fontWeight: 800, color: '#e2e8f0' }}>
                                  {label} · <strong style={{ color: '#f8fafc' }}>${Number(st.price).toFixed(2)}</strong>
                                </span>
                                <span
                                  className="mp-tag"
                                  style={{ color: tCol, borderColor: `${tCol}66`, background: `${tCol}1f`, fontSize: '0.62rem', padding: '0.08rem 0.4rem' }}
                                >
                                  {st.tier} {st.score}/100
                                </span>
                              </div>
                              <div className="mp-strength-bar-track">
                                <div className="mp-strength-bar-fill" style={{ width: `${Math.min(100, Math.max(8, st.score))}%`, background: tCol }} />
                              </div>
                              <div style={{ fontSize: '0.64rem', color: '#94a3b8', fontFamily: 'monospace', display: 'flex', justifyContent: 'space-between', flexWrap: 'wrap', gap: '0.35rem' }}>
                                <span>
                                  {st.vol_ratio}x Vol · {st.touches}x Tested · {st.delta_pct >= 0 ? `+${st.delta_pct}` : st.delta_pct}% Δ
                                </span>
                                {(st.confluences || []).length > 0 && (
                                  <span style={{ color: '#7dd3fc' }}>{st.confluences.join(' · ')}</span>
                                )}
                              </div>
                            </div>
                          );
                        })}
                      </div>
                    </div>
                  )}

                  {/* Multi-Horizon Levels Table */}
                  {dSum?.levels_summary && (
                    <div className="mp-panel">
                      <div style={{ fontSize: '0.76rem', fontWeight: 900, color: '#cbd5e1', fontFamily: 'monospace', marginBottom: '0.45rem' }}>
                        📐 MULTI-HORIZON VALUE AREAS
                      </div>
                      <table className="mp-horizon-table">
                        <thead>
                          <tr>
                            <th>Horizon</th>
                            <th>VAL</th>
                            <th>VPOC</th>
                            <th>VAH</th>
                          </tr>
                        </thead>
                        <tbody>
                          {['5d', '21d', '63d', '252d'].map((hz) => {
                            const row = dSum.levels_summary[hz];
                            if (!row) return null;
                            return (
                              <tr key={hz}>
                                <td style={{ color: '#38bdf8', fontWeight: 700 }}>{hz.toUpperCase()}</td>
                                <td>${row.val}</td>
                                <td style={{ color: '#fbbf24', fontWeight: 700 }}>${row.poc}</td>
                                <td style={{ color: '#34d399' }}>${row.vah}</td>
                              </tr>
                            );
                          })}
                        </tbody>
                      </table>
                    </div>
                  )}

                  {/* Anchored VWAP (AVWAP) Matrix */}
                  {detailData?.avwap_suite && (
                    <div className="mp-panel">
                      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '0.5rem', gap: '0.4rem', flexWrap: 'wrap' }}>
                        <span style={{ fontSize: '0.76rem', fontWeight: 900, color: '#5eead4', fontFamily: 'monospace' }}>
                          📐 ANCHORED VWAP (AVWAP) MATRIX
                        </span>
                        {(detailData.avwap_suite.avwap_confluence_count || 0) > 0 && (
                          <span className="mp-tag" style={{ color: '#67e8f9', borderColor: 'rgba(34,211,238,0.5)', background: 'rgba(34,211,238,0.14)' }}>
                            ⚡ {detailData.avwap_suite.avwap_confluence_count} Approaching
                          </span>
                        )}
                      </div>
                      <div className="tpo-avwap-grid">
                        <button
                          type="button"
                          className="mp-tele-cell"
                          style={{
                            textAlign: 'left',
                            cursor: 'pointer',
                            borderLeft: detailData.avwap_suite.session_vwap_approaching ? '3px solid #14b8a6' : undefined,
                          }}
                          onClick={() => handleAuctionInspect('VWAP')}
                          title={detailData.avwap_suite.session_vwap_approaching?.reason || 'Click to inspect Session VWAP'}
                        >
                          <div className="mp-tele-lbl">
                            Session VWAP (RTH){detailData.avwap_suite.session_vwap_approaching ? ` · ⚡ ${detailData.avwap_suite.session_vwap_approaching.direction_label}` : ''}
                          </div>
                          <div className="mp-tele-val" style={{ color: '#5eead4', fontSize: '0.72rem' }}>
                            {detailData.avwap_suite.session_vwap != null
                              ? `$${Number(detailData.avwap_suite.session_vwap).toFixed(2)}${
                                  detailData.avwap_suite.session_vwap_dist_pct != null
                                    ? ` (${detailData.avwap_suite.session_vwap_dist_pct >= 0 ? '+' : ''}${detailData.avwap_suite.session_vwap_dist_pct}%)`
                                    : ''
                                }`
                              : '-'}
                          </div>
                        </button>
                        <button
                          type="button"
                          className="mp-tele-cell"
                          style={{
                            textAlign: 'left',
                            cursor: 'pointer',
                            borderLeft: detailData.avwap_suite.wtd_avwap_approaching ? '3px solid #818cf8' : undefined,
                          }}
                          onClick={() => handleAuctionInspect('WTD_AVWAP')}
                          title={detailData.avwap_suite.wtd_avwap_approaching?.reason || 'Click to inspect Week-to-Date AVWAP'}
                        >
                          <div className="mp-tele-lbl">
                            Week-to-Date AVWAP{detailData.avwap_suite.wtd_avwap_approaching ? ` · ⚡ ${detailData.avwap_suite.wtd_avwap_approaching.direction_label}` : ''}
                          </div>
                          <div className="mp-tele-val" style={{ color: '#a5b4fc', fontSize: '0.72rem' }}>
                            {detailData.avwap_suite.wtd_avwap != null
                              ? `$${Number(detailData.avwap_suite.wtd_avwap).toFixed(2)}${
                                  detailData.avwap_suite.wtd_avwap_dist_pct != null
                                    ? ` (${detailData.avwap_suite.wtd_avwap_dist_pct >= 0 ? '+' : ''}${detailData.avwap_suite.wtd_avwap_dist_pct}%)`
                                    : ''
                                }`
                              : '-'}
                          </div>
                        </button>
                        {(detailData.avwap_suite.anchors || []).map((anc) => (
                          <button
                            key={anc.key}
                            type="button"
                            className="mp-tele-cell"
                            onClick={() => handleAuctionInspect('AVWAP_ANCHOR', anc)}
                            style={{
                              textAlign: 'left',
                              cursor: 'pointer',
                              borderLeft: anc.approaching_status ? `3px solid ${anc.color || '#38bdf8'}` : undefined,
                            }}
                            title={anc.reason || `Anchored ${anc.anchor_date}`}
                          >
                            <div className="mp-tele-lbl">
                              {anc.label}{anc.direction_label ? ` · ⚡ ${anc.direction_label}` : ''}
                            </div>
                            <div className="mp-tele-val" style={{ color: anc.side === 'ABOVE' ? '#34d399' : '#fb7185', fontSize: '0.72rem' }}>
                              ${Number(anc.price || 0).toFixed(2)} ({anc.dist_pct >= 0 ? '+' : ''}{anc.dist_pct}%)
                            </div>
                          </button>
                        ))}
                      </div>
                    </div>
                  )}

                  {/* Institutional Options & Gamma Context */}
                  {detailData?.options_data?.available && (
                    <div className="mp-panel">
                      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '0.45rem', gap: '0.4rem', flexWrap: 'wrap' }}>
                        <span style={{ fontSize: '0.76rem', fontWeight: 900, color: '#f472b6', fontFamily: 'monospace' }}>
                          ⚡ INSTITUTIONAL OPTIONS & GAMMA CONTEXT
                        </span>
                        <span
                          className="mp-tag"
                          style={{
                            color: detailData.options_data.net_gex < 0 ? '#fda4af' : '#34d399',
                            borderColor: detailData.options_data.net_gex < 0 ? 'rgba(244,63,94,0.45)' : 'rgba(16,185,129,0.45)',
                          }}
                        >
                          {detailData.options_data.amt_options_confluence?.replace(/_/g, ' ')}
                        </span>
                      </div>
                      <p style={{ fontSize: '0.72rem', color: '#cbd5e1', margin: '0 0 0.55rem 0', lineHeight: 1.4 }}>
                        {detailData.options_data.amt_options_note}
                      </p>
                      <div className="mp-telemetry-grid" style={{ gridTemplateColumns: '1fr 1fr' }}>
                        <div className="mp-tele-cell">
                          <div className="mp-tele-lbl">Dealer Net GEX</div>
                          <div className="mp-tele-val" style={{ color: detailData.options_data.net_gex != null && detailData.options_data.net_gex < 0 ? '#fb7185' : '#34d399' }}>
                            {detailData.options_data.net_gex != null
                              ? `$${detailData.options_data.net_gex}M (${detailData.options_data.gex_regime === 'NEGATIVE_GAMMA' ? 'Neg' : 'Pos'})`
                              : 'Chain Walls Only'}
                          </div>
                        </div>
                        <div className="mp-tele-cell">
                          <div className="mp-tele-lbl">Max Pain / Dist</div>
                          <div className="mp-tele-val" style={{ color: '#f9a8d4' }}>
                            {detailData.options_data.max_pain != null
                              ? `$${detailData.options_data.max_pain} (${detailData.options_data.max_pain_dist_pct >= 0 ? '+' : ''}${detailData.options_data.max_pain_dist_pct}%)`
                              : '-'}
                          </div>
                        </div>
                        <div className="mp-tele-cell">
                          <div className="mp-tele-lbl">Call Flow% / PCR Vol</div>
                          <div className="mp-tele-val" style={{ color: '#38bdf8' }}>
                            {detailData.options_data.call_vol_pct != null
                              ? `${detailData.options_data.call_vol_pct}%C · PCR ${detailData.options_data.pcr_vol}`
                              : '-'}
                          </div>
                        </div>
                        <div className="mp-tele-cell">
                          <div className="mp-tele-lbl">30D IV / IV Rank / Skew</div>
                          <div className="mp-tele-val" style={{ fontSize: '0.71rem' }}>
                            {detailData.options_data.atm_iv_30d != null
                              ? `${detailData.options_data.atm_iv_30d}% · IVR ${detailData.options_data.iv_rank}% · ${detailData.options_data.skew_25d}`
                              : '-'}
                          </div>
                        </div>
                        <button
                          type="button"
                          className="mp-tele-cell"
                          style={{
                            textAlign: 'left',
                            cursor: 'pointer',
                            borderLeft: detailData.options_data.call_wall != null ? `${detailData.options_data.call_wall_thickness || 2}px solid #10b981` : undefined,
                          }}
                          onClick={() => handleAuctionInspect('CALL_WALL')}
                          title={detailData.options_data.call_wall_gamma_reason || 'Click to inspect Call Wall on TPO chart'}
                        >
                          <div className="mp-tele-lbl">
                            Call Wall (Res) {detailData.options_data.call_wall_tier ? `· ${detailData.options_data.call_wall_tier} ${detailData.options_data.call_wall_strength}/100` : ''}
                          </div>
                          <div className="mp-tele-val" style={{ color: '#34d399', fontSize: '0.7rem' }}>
                            {detailData.options_data.call_wall != null
                              ? `$${Number(detailData.options_data.call_wall).toFixed(2)} (${detailData.options_data.call_wall_dist_pct >= 0 ? '+' : ''}${detailData.options_data.call_wall_dist_pct}% · ${((detailData.options_data.call_wall_oi || 0) / 1000).toFixed(1)}k OI${detailData.options_data.call_wall_gex_m != null ? ` · GEX $${detailData.options_data.call_wall_gex_m}M` : ''})`
                              : '-'}
                          </div>
                          {detailData.options_data.call_wall_gamma_short && (
                            <div style={{ fontSize: '0.6rem', color: '#a7f3d0', marginTop: '2px', fontFamily: 'monospace' }}>
                              ⚡ {detailData.options_data.call_wall_gamma_short}
                            </div>
                          )}
                        </button>
                        <button
                          type="button"
                          className="mp-tele-cell"
                          style={{
                            textAlign: 'left',
                            cursor: 'pointer',
                            borderLeft: detailData.options_data.put_wall != null ? `${detailData.options_data.put_wall_thickness || 2}px solid #f43f5e` : undefined,
                          }}
                          onClick={() => handleAuctionInspect('PUT_WALL')}
                          title={detailData.options_data.put_wall_gamma_reason || 'Click to inspect Put Wall on TPO chart'}
                        >
                          <div className="mp-tele-lbl">
                            Put Wall (Sup) {detailData.options_data.put_wall_tier ? `· ${detailData.options_data.put_wall_tier} ${detailData.options_data.put_wall_strength}/100` : ''}
                          </div>
                          <div className="mp-tele-val" style={{ color: '#fda4af', fontSize: '0.7rem' }}>
                            {detailData.options_data.put_wall != null
                              ? `$${Number(detailData.options_data.put_wall).toFixed(2)} (${detailData.options_data.put_wall_dist_pct >= 0 ? '+' : ''}${detailData.options_data.put_wall_dist_pct}% · ${((detailData.options_data.put_wall_oi || 0) / 1000).toFixed(1)}k OI${detailData.options_data.put_wall_gex_m != null ? ` · GEX $${detailData.options_data.put_wall_gex_m}M` : ''})`
                              : '-'}
                          </div>
                          {detailData.options_data.put_wall_gamma_short && (
                            <div style={{ fontSize: '0.6rem', color: '#fecdd3', marginTop: '2px', fontFamily: 'monospace' }}>
                              ⚡ {detailData.options_data.put_wall_gamma_short}
                            </div>
                          )}
                        </button>
                      </div>
                      <div style={{ display: 'flex', gap: '0.35rem', flexWrap: 'wrap', marginTop: '0.5rem' }}>
                        {detailData.options_data.flow_signal_badge && (
                          <span className="mp-tag" style={{ color: '#7dd3fc' }}>{detailData.options_data.flow_signal_badge}</span>
                        )}
                        {detailData.options_data.vanna_rally_badge && (
                          <span className="mp-tag" style={{ color: '#fde68a' }}>{detailData.options_data.vanna_rally_badge}</span>
                        )}
                        {detailData.options_data.event_vol_badge && (
                          <span className="mp-tag" style={{ color: '#6ee7b7' }}>{detailData.options_data.event_vol_badge}</span>
                        )}
                      </div>
                      {(detailData.options_data.unusual_contracts || []).length > 0 && (
                        <div style={{ marginTop: '0.55rem' }}>
                          <div style={{ fontSize: '0.67rem', fontWeight: 800, color: '#94a3b8', fontFamily: 'monospace', marginBottom: '0.25rem' }}>
                            TOP UNUSUAL CONTRACTS (REAL OI/VOL)
                          </div>
                          <table className="tpo-opt-table">
                            <thead>
                              <tr style={{ color: '#64748b' }}>
                                <th>Type</th>
                                <th>Strike</th>
                                <th>Exp</th>
                                <th>Vol</th>
                                <th>OI</th>
                                <th>V/OI</th>
                              </tr>
                            </thead>
                            <tbody>
                              {detailData.options_data.unusual_contracts.map((uc, ui) => (
                                <tr key={ui}>
                                  <td style={{ color: uc.type === 'CALL' ? '#34d399' : '#fb7185', fontWeight: 800 }}>{uc.type}</td>
                                  <td>${uc.strike}</td>
                                  <td style={{ color: '#94a3b8' }}>{uc.expiry}</td>
                                  <td>{(uc.volume || 0).toLocaleString()}</td>
                                  <td style={{ color: '#94a3b8' }}>{(uc.oi || 0).toLocaleString()}</td>
                                  <td style={{ color: '#fbbf24', fontWeight: 800 }}>{uc.vol_oi}x</td>
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </div>
                      )}
                    </div>
                  )}

                  {/* 6-Point AMT Pre-Trade Checklist */}
                  {dSum?.amt_checklist && (
                    <div className="mp-panel">
                      <div style={{ fontSize: '0.76rem', fontWeight: 900, color: '#cbd5e1', fontFamily: 'monospace', marginBottom: '0.45rem' }}>
                        ✅ AMT PRE-TRADE CHECKLIST
                      </div>
                      <div style={{ display: 'flex', flexDirection: 'column', gap: '0.35rem' }}>
                        {dSum.amt_checklist.map((ck, idx) => (
                          <div key={idx} style={{ display: 'flex', alignItems: 'center', gap: '0.45rem', fontSize: '0.75rem', color: ck.pass ? '#d1fae5' : '#94a3b8' }}>
                            {ck.pass ? <CheckCircle2 size={14} color="#10b981" /> : <XCircle size={14} color="#64748b" />}
                            <span>{ck.label}</span>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}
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
