import React, { useState, useEffect, useMemo, useRef } from 'react';
import { createPortal } from 'react-dom';
import {
  RefreshCw,
  Search,
  Layers,
  Activity,
  X,
  BarChart2,
  Zap,
  ZoomIn,
  ZoomOut,
  RotateCcw,
  Maximize2,
  Minimize2,
  Radio,
  Info,
} from 'lucide-react';
import TerminalInfoGuide, { FOOTPRINT_GUIDE_TABS } from './TerminalInfoGuide';
import './FootprintScreener.css';

const FOOTPRINT_SCANS = [
  { id: 'ALL', label: '🌐 All Scans' },
  { id: 'A_PLUS_CONFLUENCE', label: '🔥 A+ AMT+OF Confluence' },
  { id: 'STACKED_BUY_IMBALANCE', label: '🟢 Stacked Buy' },
  { id: 'STACKED_SELL_IMBALANCE', label: '🔴 Stacked Sell' },
  { id: 'BULLISH_ABSORPTION', label: '🛡️ Bullish Absorption' },
  { id: 'BEARISH_ABSORPTION', label: '🧱 Bearish Absorption' },
  { id: 'ICEBERG_BID', label: '🧊 Bid Iceberg' },
  { id: 'ICEBERG_ASK', label: '🧊 Ask Iceberg' },
  { id: 'DELTA_DIVERGENCE_BULL', label: '⚡ Bull Delta Div' },
  { id: 'DELTA_DIVERGENCE_BEAR', label: '⚠️ Bear Delta Div' },
  { id: 'TRAPPED_SELLERS_REVERSAL', label: '🪤 Trapped Sellers' },
  { id: 'TRAPPED_BUYERS_REVERSAL', label: '🚨 Trapped Buyers' },
  { id: 'POC_MIGRATION_UP', label: '📈 POC Stepping Up' },
  { id: 'UNFINISHED_AUCTION', label: '⚠ Unfinished Auctions' },
];

const confluenceBadgeStyle = (grade) => {
  if (grade === 'A+') return { color: '#fbbf24', border: 'rgba(245, 158, 11, 0.65)', bg: 'rgba(245, 158, 11, 0.16)' };
  if (grade === 'A') return { color: '#34d399', border: 'rgba(16, 185, 129, 0.55)', bg: 'rgba(16, 185, 129, 0.14)' };
  if (grade === 'CONFLICT') return { color: '#fda4af', border: 'rgba(244, 63, 94, 0.55)', bg: 'rgba(244, 63, 94, 0.14)' };
  return { color: '#7dd3fc', border: 'rgba(56, 189, 248, 0.4)', bg: 'rgba(56, 189, 248, 0.1)' };
};

const shortLevelCode = (kind) => {
  if (kind === 'CALL_WALL') return 'CW';
  if (kind === 'PUT_WALL') return 'PW';
  if (kind === 'ZERO_GAMMA') return 'Zγ';
  if (kind === 'MAX_PAIN') return 'MP';
  if (kind === '21D_VAH') return '21H';
  if (kind === '21D_POC') return '21P';
  if (kind === '21D_VAL') return '21L';
  if (kind === 'VAH') return 'SH';
  if (kind === 'VAL') return 'SL';
  return kind;
};

const signalShortTag = (sigKey) => {
  switch (sigKey) {
    case 'STACKED_BUY_IMBALANCE':
      return { short: '🟢 IMB+', color: '#34d399', bg: 'rgba(16,185,129,0.24)', kind: 'imb_buy' };
    case 'STACKED_SELL_IMBALANCE':
      return { short: '🔴 IMB−', color: '#fda4af', bg: 'rgba(244,63,94,0.24)', kind: 'imb_sell' };
    case 'TRAPPED_SELLERS_REVERSAL':
      return { short: '🪤 TRAP↑', color: '#d8b4fe', bg: 'rgba(192,132,252,0.28)', kind: 'trap' };
    case 'TRAPPED_BUYERS_REVERSAL':
      return { short: '🚨 TRAP↓', color: '#fda4af', bg: 'rgba(244,63,94,0.28)', kind: 'trap' };
    case 'BULLISH_ABSORPTION':
      return { short: '🛡️ ABS↑', color: '#fde68a', bg: 'rgba(251,191,36,0.25)', kind: 'absorb' };
    case 'BEARISH_ABSORPTION':
      return { short: '🧱 ABS↓', color: '#fdba74', bg: 'rgba(249,115,22,0.25)', kind: 'absorb' };
    case 'ICEBERG_BID':
      return { short: '🧊 ICE↑', color: '#22d3ee', bg: 'rgba(6,182,212,0.26)', kind: 'absorb' };
    case 'ICEBERG_ASK':
      return { short: '🧊 ICE↓', color: '#fb7185', bg: 'rgba(244,63,94,0.26)', kind: 'absorb' };
    case 'DELTA_DIVERGENCE_BULL':
      return { short: '⚡ DIV↑', color: '#f9a8d4', bg: 'rgba(244,114,182,0.24)', kind: 'div' };
    case 'DELTA_DIVERGENCE_BEAR':
      return { short: '⚠️ DIV↓', color: '#f9a8d4', bg: 'rgba(244,114,182,0.24)', kind: 'div' };
    case 'UNFINISHED_AUCTION_HIGH':
      return { short: '⚠ UNF H', color: '#fdba74', bg: 'rgba(251,146,60,0.26)', kind: 'unf' };
    case 'UNFINISHED_AUCTION_LOW':
      return { short: '⚠ UNF L', color: '#fdba74', bg: 'rgba(251,146,60,0.26)', kind: 'unf' };
    case 'POC_MIGRATION_UP':
      return { short: '📈 POC↑', color: '#7dd3fc', bg: 'rgba(56,189,248,0.22)', kind: 'poc' };
    case 'ZERO_PRINT_EXHAUSTION':
      return { short: '💨 EXH', color: '#94a3b8', bg: 'rgba(148,163,184,0.2)', kind: 'unf' };
    default:
      return { short: String(sigKey || 'SIG').slice(0, 7), color: '#cbd5e1', bg: 'rgba(148,163,184,0.2)', kind: 'poc' };
  }
};

const fmtVol = (v) => {
  const n = Math.abs(Number(v || 0));
  const sign = v < 0 ? '-' : '';
  if (n >= 1e6) return `${sign}${(n / 1e6).toFixed(1)}M`;
  if (n >= 1e3) return `${sign}${(n / 1e3).toFixed(1)}k`;
  return `${sign}${Math.round(n)}`;
};

function CvdMiniSparkline({ series, width = 320, height = 74 }) {
  const pts = series || [];
  if (pts.length < 3) return null;

  const cvds = pts.map((p) => Number(p.cvd || 0));
  const deltas = pts.map((p) => Number(p.delta || 0));
  const cMin = Math.min(0, ...cvds);
  const cMax = Math.max(1, ...cvds);
  const cSpan = Math.max(1, cMax - cMin);
  const dMax = Math.max(1, ...deltas.map((d) => Math.abs(d)));

  const polyPts = cvds
    .map((v, i) => {
      const x = 6 + (i / Math.max(1, cvds.length - 1)) * (width - 12);
      const y = height - 10 - ((v - cMin) / cSpan) * (height - 20);
      return `${x.toFixed(1)},${y.toFixed(1)}`;
    })
    .join(' ');

  const zeroY = height - 10 - ((0 - cMin) / cSpan) * (height - 20);
  const barW = Math.max(3, (width - 16) / pts.length - 2);
  const lastCvd = cvds[cvds.length - 1] || 0;

  return (
    <svg
      viewBox={`0 0 ${width} ${height}`}
      style={{ width: '100%', height: `${height}px`, background: 'rgba(6, 10, 18, 0.85)', borderRadius: '7px', border: '1px solid rgba(148,163,184,0.14)' }}
    >
      <line x1={0} y1={zeroY} x2={width} y2={zeroY} stroke="rgba(148,163,184,0.28)" strokeDasharray="3 3" strokeWidth="1" />
      {deltas.map((d, i) => {
        const x = 8 + (i / Math.max(1, deltas.length - 1)) * (width - 16) - barW / 2;
        const bh = Math.max(2, (Math.abs(d) / dMax) * (height * 0.28));
        const y = d >= 0 ? zeroY - bh : zeroY;
        return <rect key={i} x={x} y={y} width={barW} height={bh} rx="1" fill={d >= 0 ? 'rgba(16,185,129,0.45)' : 'rgba(244,63,94,0.45)'} />;
      })}
      <polyline fill="none" stroke={lastCvd >= 0 ? '#34d399' : '#fb7185'} strokeWidth="1.9" points={polyPts} />
    </svg>
  );
}

function FootprintClusterGrid({ fp, isFullChart, onInspectSignal, focusedCandleIdx }) {
  const [cellMode, setCellMode] = useState('BID_ASK'); // BID_ASK | DELTA | VOL_DELTA
  const [fullDayMode, setFullDayMode] = useState(true);
  const [visibleCandles, setVisibleCandles] = useState(78);
  const [hoveredCell, setHoveredCell] = useState(null);
  const [showOnChartMarks, setShowOnChartMarks] = useState(true);
  const [showIcebergLines, setShowIcebergLines] = useState(true);
  const [showGexLines, setShowGexLines] = useState(true);
  const gridScrollRef = useRef(null);

  const allCandles = fp?.candles || [];
  const totalCandles = allCandles.length;
  const effCount = fullDayMode ? totalCandles : Math.min(totalCandles, visibleCandles);
  const startIdx = Math.max(0, totalCandles - effCount);
  const visCandles = allCandles.slice(startIdx);
  const pricesDesc = fp?.prices_desc || [];
  const sessionProfile = fp?.session_profile || [];
  const structLevels = fp?.amt_confluence?.structural_levels || [];
  const stackedZones = fp?.stacked_zones || [];
  const signals = fp?.signals || [];
  const lbt = fp?.live_bar_telemetry;
  const lastGlobalIdx = totalCandles > 0 ? allCandles[totalCandles - 1].candle_idx : -1;

  useEffect(() => {
    setFullDayMode(true);
    setVisibleCandles(totalCandles || 78);
    const t = setTimeout(() => {
      if (gridScrollRef.current) {
        gridScrollRef.current.scrollLeft = gridScrollRef.current.scrollWidth;
      }
    }, 40);
    return () => clearTimeout(t);
  }, [fp?.ticker, fp?.timeframe, totalCandles]);

  const colW = cellMode === 'BID_ASK'
    ? (visCandles.length >= 40 ? 96 : 112)
    : (visCandles.length >= 40 ? 74 : 86);
  const minTableW = 118 + visCandles.length * colW + 130;
  const gridCols = `118px repeat(${visCandles.length}, minmax(0, 1fr)) 130px`;
  const spot = Number(fp?.spot_price || 0);
  const binStep = Number(fp?.bin_size || 0.25);

  const isIcebergBroken = (ic, spotVal, stepVal) => {
    if (!ic) return false;
    const st = String(ic.status || '').toUpperCase();
    if (ic.is_holding === false || st.startsWith('BROKEN')) return true;
    const pxVal = Number(ic.price || 0);
    const pad = Math.max(0.05, Number(stepVal || 0.25) * 0.5);
    if (ic.side === 'BID_ICEBERG' && spotVal > 0 && pxVal > spotVal + pad) return true;
    if (ic.side === 'ASK_ICEBERG' && spotVal > 0 && pxVal < spotVal - pad) return true;
    return false;
  };

  const rowLevelsMap = useMemo(() => {
    const map = {};
    pricesDesc.forEach((px, idx) => {
      const matched = [];
      for (const lv of structLevels) {
        if (lv.kind === 'VPOC' || lv.kind === 'VWAP') continue;
        if (Math.abs(Number(px) - Number(lv.price)) <= binStep * 0.55) {
          matched.push(lv);
        }
      }
      if (matched.length > 0) map[idx] = matched.slice(0, 2);
    });
    return map;
  }, [pricesDesc, structLevels, binStep]);

  const { icebergRowMap, outOfGridIcebergs, icebergLineCount } = useMemo(() => {
    const map = {};
    const above = [];
    const below = [];
    if (!showIcebergLines || pricesDesc.length === 0) {
      return { icebergRowMap: map, outOfGridIcebergs: { above, below }, icebergLineCount: 0 };
    }
    const allIce = [
      ...(fp?.iceberg_detector?.icebergs || []).map((ic) => ({ ...ic, tier: 1 })),
      ...(fp?.cluster_icebergs || []).map((ic) => ({ ...ic, tier: 2 })),
    ].map((ic) => ({
      ...ic,
      broken: isIcebergBroken(ic, spot, binStep),
    }));
    if (allIce.length === 0) {
      return { icebergRowMap: map, outOfGridIcebergs: { above, below }, icebergLineCount: 0 };
    }
    const maxPx = Number(pricesDesc[0]);
    const minPx = Number(pricesDesc[pricesDesc.length - 1]);
    const scoreIce = (ic) => {
      const conf = Number(ic.confidence || 0);
      const tierBonus = ic.tier === 1 ? 8 : 0;
      const statusAdj = ic.broken ? -25 : 0;
      return conf + tierBonus + statusAdj;
    };
    const grouped = {};
    for (const ic of allIce) {
      const target = Number(ic.price);
      if (!Number.isFinite(target) || target <= 0) continue;
      if (target > maxPx + binStep * 0.85) {
        above.push(ic);
        continue;
      }
      if (target < minPx - binStep * 0.85) {
        below.push(ic);
        continue;
      }
      let bestIdx = 0;
      let bestDist = Infinity;
      for (let i = 0; i < pricesDesc.length; i += 1) {
        const d = Math.abs(Number(pricesDesc[i]) - target);
        if (d < bestDist) {
          bestDist = d;
          bestIdx = i;
        }
      }
      if (!grouped[bestIdx]) grouped[bestIdx] = { bid: [], ask: [] };
      if (ic.side === 'BID_ICEBERG') grouped[bestIdx].bid.push(ic);
      else grouped[bestIdx].ask.push(ic);
    }
    let count = 0;
    Object.entries(grouped).forEach(([idx, sides]) => {
      const bidSorted = [...sides.bid].sort((a, b) => scoreIce(b) - scoreIce(a));
      const askSorted = [...sides.ask].sort((a, b) => scoreIce(b) - scoreIce(a));
      const bid = bidSorted[0] ? { ...bidSorted[0], extraCount: Math.max(0, bidSorted.length - 1), allItems: bidSorted } : null;
      const ask = askSorted[0] ? { ...askSorted[0], extraCount: Math.max(0, askSorted.length - 1), allItems: askSorted } : null;
      if (bid) count += 1;
      if (ask) count += 1;
      map[idx] = { bid, ask };
    });
    above.sort((a, b) => Number(b.price) - Number(a.price));
    below.sort((a, b) => Number(b.price) - Number(a.price));
    return { icebergRowMap: map, outOfGridIcebergs: { above, below }, icebergLineCount: count };
  }, [showIcebergLines, fp?.iceberg_detector, fp?.cluster_icebergs, pricesDesc, binStep, spot]);

  const { gexRowMap, outOfGridGex, inGridGexCount } = useMemo(() => {
    const rMap = {};
    const above = [];
    const below = [];
    const g = fp?.gex_levels || {};
    const wm = fp?.wall_movement || {};
    const rawWalls = [
      { kind: 'CALL_WALL', short: 'CW', label: 'CALL WALL', color: '#fb923c', bg: 'rgba(46, 23, 8, 0.94)', price: g.call_wall ?? fp?.amt_confluence?.call_wall, trend: wm.call_wall_trend, delta: wm.call_wall_delta, intra: g.intraday_call_wall },
      { kind: 'PUT_WALL', short: 'PW', label: 'PUT WALL', color: '#34d399', bg: 'rgba(6, 36, 26, 0.94)', price: g.put_wall ?? fp?.amt_confluence?.put_wall, trend: wm.put_wall_trend, delta: wm.put_wall_delta, intra: g.intraday_put_wall },
      { kind: 'ZERO_GAMMA', short: 'Zγ', label: 'ZERO γ / FLIP', color: '#c084fc', bg: 'rgba(34, 15, 52, 0.94)', price: g.zero_gamma ?? g.gamma_flip ?? fp?.amt_confluence?.zero_gamma, delta: wm.gamma_flip_delta },
      { kind: 'MAX_PAIN', short: 'MP', label: 'MAX PAIN', color: '#cbd5e1', bg: 'rgba(15, 23, 42, 0.94)', price: g.max_pain ?? fp?.amt_confluence?.max_pain },
    ].filter((w) => w.price != null && Number(w.price) > 0);

    if (pricesDesc.length === 0) {
      return { gexRowMap: rMap, outOfGridGex: { above, below }, inGridGexCount: 0 };
    }
    const maxPx = Number(pricesDesc[0]);
    const minPx = Number(pricesDesc[pricesDesc.length - 1]);

    for (const w of rawWalls) {
      const px = Number(w.price);
      const distPct = spot > 0 ? ((px - spot) / spot) * 100 : 0;
      const trendArrow = w.trend === 'ROLLING_UP' || w.trend === 'STEPPING_UP' ? '▲' : (w.trend === 'SLIDING_DOWN' || w.trend === 'DROPPING_DOWN' ? '▼' : '');
      const item = { ...w, price: px, distPct, trendArrow };

      if (px > maxPx + binStep * 0.75) {
        above.push(item);
        continue;
      }
      if (px < minPx - binStep * 0.75) {
        below.push(item);
        continue;
      }
      let bestIdx = 0;
      let bestDist = Infinity;
      for (let i = 0; i < pricesDesc.length; i += 1) {
        const d = Math.abs(Number(pricesDesc[i]) - px);
        if (d < bestDist) {
          bestDist = d;
          bestIdx = i;
        }
      }
      if (!rMap[bestIdx]) rMap[bestIdx] = [];
      rMap[bestIdx].push(item);
    }
    above.sort((a, b) => b.price - a.price);
    below.sort((a, b) => b.price - a.price);
    return { gexRowMap: rMap, outOfGridGex: { above, below }, inGridGexCount: Object.keys(rMap).length };
  }, [fp?.gex_levels, fp?.wall_movement, fp?.amt_confluence, pricesDesc, binStep, spot]);

  const { signalsByCandle, cellMarkersMap } = useMemo(() => {
    const byCandle = {};
    const byCell = {};
    if (!showOnChartMarks || pricesDesc.length === 0) {
      return { signalsByCandle: byCandle, cellMarkersMap: byCell };
    }

    const nearestRow = (targetPx) => {
      let bestIdx = 0;
      let bestDist = Infinity;
      const t = Number(targetPx || 0);
      for (let i = 0; i < pricesDesc.length; i += 1) {
        const d = Math.abs(Number(pricesDesc[i]) - t);
        if (d < bestDist) {
          bestDist = d;
          bestIdx = i;
        }
      }
      return bestIdx;
    };

    const getUnfinishedAnchor = (visIdx, targetPx, isHigh) => {
      const px = Number(targetPx || 0);
      if (px <= 0) return null;
      const reasons = [];
      const sessTol = binStep * 0.75;
      const srTol = binStep * 1.15;

      if (isHigh && fp?.session_high && Math.abs(px - Number(fp.session_high)) <= sessTol) {
        reasons.push('Session High');
      } else if (!isHigh && fp?.session_low && Math.abs(px - Number(fp.session_low)) <= sessTol) {
        reasons.push('Session Low');
      }

      if (visIdx >= 0 && visIdx < visCandles.length) {
        const curC = visCandles[visIdx];
        const curVal = Number(isHigh ? curC.high : curC.low);
        const loJ = Math.max(0, visIdx - 2);
        const hiJ = Math.min(visCandles.length - 1, visIdx + 2);
        const nbrs = [];
        for (let j = loJ; j <= hiJ; j += 1) {
          if (j !== visIdx) nbrs.push(Number(isHigh ? visCandles[j].high : visCandles[j].low));
        }
        if (nbrs.length > 0) {
          if (isHigh && curVal >= Math.max(...nbrs) - 1e-6 && nbrs.some((v) => curVal > v + 1e-6)) {
            reasons.push('Swing High');
          } else if (!isHigh && curVal <= Math.min(...nbrs) + 1e-6 && nbrs.some((v) => curVal < v - 1e-6)) {
            reasons.push('Swing Low');
          }
        }
      }

      for (const lv of structLevels) {
        if (lv.price && Math.abs(px - Number(lv.price)) <= srTol) {
          if (!reasons.includes(lv.label)) reasons.push(lv.label);
        }
      }

      for (const sz of stackedZones) {
        if (sz.active !== false && px >= Number(sz.low) - binStep * 0.5 && px <= Number(sz.high) + binStep * 0.5) {
          const zLbl = sz.side === 'BUY' ? 'Stacked Buy S/R' : 'Stacked Sell S/R';
          if (!reasons.includes(zLbl)) reasons.push(zLbl);
        }
      }

      return reasons.length > 0 ? reasons.slice(0, 3).join(' · ') : null;
    };

    const visIdxByCandleId = {};
    visCandles.forEach((c, i) => {
      visIdxByCandleId[c.candle_idx] = i;
    });

    for (const sig of signals) {
      const cIdx = sig.candle_idx;
      if (cIdx === undefined || cIdx === null) continue;
      const isUnf = sig.key === 'UNFINISHED_AUCTION_HIGH' || sig.key === 'UNFINISHED_AUCTION_LOW';
      let effSig = sig;
      if (isUnf) {
        const isHi = sig.key === 'UNFINISHED_AUCTION_HIGH';
        const anchor = sig.anchor || getUnfinishedAnchor(visIdxByCandleId[cIdx] ?? -1, sig.price, isHi);
        if (!anchor) continue;
        effSig = { ...sig, anchor };
      }
      if (!byCandle[cIdx]) byCandle[cIdx] = [];
      byCandle[cIdx].push(effSig);
      const rIdx = nearestRow(effSig.price);
      const k = `${cIdx}:${rIdx}`;
      if (!byCell[k]) byCell[k] = [];
      if (!byCell[k].some((x) => x.key === effSig.key)) {
        byCell[k].push(effSig);
      }
    }

    // Mark per-candle Unfinished High / Unfinished Low ONLY at structural Swing/Session/S-R/Wall extremes
    visCandles.forEach((cdl, vIdx) => {
      const cells = cdl.cells || [];
      if (cdl.unfinished_high) {
        const topR = cells.findIndex((c) => Boolean(c));
        if (topR >= 0) {
          const anchor = getUnfinishedAnchor(vIdx, cdl.high ?? pricesDesc[topR], true);
          if (anchor) {
            const k = `${cdl.candle_idx}:${topR}`;
            if (!byCell[k]) byCell[k] = [];
            if (!byCell[k].some((x) => x.key === 'UNFINISHED_AUCTION_HIGH')) {
              byCell[k].push({
                key: 'UNFINISHED_AUCTION_HIGH',
                side: 'NEUTRAL',
                label: 'Unfinished High',
                anchor,
                price: pricesDesc[topR],
                time_label: cdl.time_label,
                candle_idx: cdl.candle_idx,
                detail: `Structural Unfinished High at $${Number(pricesDesc[topR]).toFixed(2)} (${cdl.time_label} · ${anchor}) — two-way liquidity left at resistance/swing extreme often acts as a revisit magnet.`,
              });
            }
          }
        }
      }
      if (cdl.unfinished_low) {
        let botR = -1;
        for (let r = cells.length - 1; r >= 0; r -= 1) {
          if (cells[r]) {
            botR = r;
            break;
          }
        }
        if (botR >= 0) {
          const anchor = getUnfinishedAnchor(vIdx, cdl.low ?? pricesDesc[botR], false);
          if (anchor) {
            const k = `${cdl.candle_idx}:${botR}`;
            if (!byCell[k]) byCell[k] = [];
            if (!byCell[k].some((x) => x.key === 'UNFINISHED_AUCTION_LOW')) {
              byCell[k].push({
                key: 'UNFINISHED_AUCTION_LOW',
                side: 'NEUTRAL',
                label: 'Unfinished Low',
                anchor,
                price: pricesDesc[botR],
                time_label: cdl.time_label,
                candle_idx: cdl.candle_idx,
                detail: `Structural Unfinished Low at $${Number(pricesDesc[botR]).toFixed(2)} (${cdl.time_label} · ${anchor}) — two-way liquidity left at support/swing extreme remains a magnet for retest.`,
              });
            }
          }
        }
      }
    });

    return { signalsByCandle: byCandle, cellMarkersMap: byCell };
  }, [showOnChartMarks, signals, pricesDesc, visCandles, structLevels, stackedZones, binStep, fp?.session_high, fp?.session_low]);

  const { zoneCellMap, zoneRailMap } = useMemo(() => {
    const cMap = {};
    const rMap = {};
    if (!showOnChartMarks || pricesDesc.length === 0) {
      return { zoneCellMap: cMap, zoneRailMap: rMap };
    }
    const activeZones = stackedZones.filter((sz) => sz.active !== false);
    if (activeZones.length === 0) {
      return { zoneCellMap: cMap, zoneRailMap: rMap };
    }
    pricesDesc.forEach((px, rIdx) => {
      const pVal = Number(px);
      for (const sz of activeZones) {
        if (pVal >= Number(sz.low) - binStep * 0.35 && pVal <= Number(sz.high) + binStep * 0.35) {
          rMap[rIdx] = sz.side; // BUY | SELL
          for (const cdl of visCandles) {
            if (cdl.candle_idx >= sz.candle_idx) {
              cMap[`${cdl.candle_idx}:${rIdx}`] = sz.side;
            }
          }
        }
      }
    });
    return { zoneCellMap: cMap, zoneRailMap: rMap };
  }, [showOnChartMarks, stackedZones, pricesDesc, visCandles, binStep]);

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '0.6rem' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.45rem' }}>
        <div style={{ display: 'flex', gap: '0.35rem', flexWrap: 'wrap', alignItems: 'center' }}>
          {[
            { id: 'BID_ASK', label: 'Bid × Ask Clusters' },
            { id: 'DELTA', label: 'Delta Heatmap' },
            { id: 'VOL_DELTA', label: 'Vol + Δ' },
          ].map((m) => (
            <button
              key={m.id}
              type="button"
              className={`fp-pill ${cellMode === m.id ? 'active' : ''}`}
              onClick={() => setCellMode(m.id)}
              style={{ fontSize: '0.68rem', padding: '0.24rem 0.52rem' }}
            >
              {m.label}
            </button>
          ))}
          <button
            type="button"
            className={`fp-pill ${showOnChartMarks ? 'active' : ''}`}
            onClick={() => setShowOnChartMarks((v) => !v)}
            style={{ fontSize: '0.68rem', padding: '0.24rem 0.52rem' }}
            title="Show or hide Imbalance Zones, Traps, Absorption, Divergences & Unfinished Auctions directly on the chart"
          >
            🏷️ On-Chart Marks {showOnChartMarks ? 'ON' : 'OFF'}
          </button>
          <button
            type="button"
            data-testid="fp-iceberg-lines-toggle"
            className={`fp-pill ${showIcebergLines ? 'active' : ''}`}
            onClick={() => setShowIcebergLines((v) => !v)}
            style={{
              fontSize: '0.68rem',
              padding: '0.24rem 0.52rem',
              borderColor: showIcebergLines ? 'rgba(34,211,238,0.65)' : undefined,
              color: showIcebergLines ? '#22d3ee' : undefined,
              background: showIcebergLines ? 'rgba(34,211,238,0.14)' : undefined,
            }}
            title="Toggle full-width horizontal Bid/Ask Iceberg Support & Resistance lines across the chart"
          >
            🧊 Iceberg Lines{icebergLineCount > 0 ? ` (${icebergLineCount})` : ''} {showIcebergLines ? 'ON' : 'OFF'}
          </button>
          <button
            type="button"
            data-testid="fp-gex-lines-toggle"
            className={`fp-pill ${showGexLines ? 'active' : ''}`}
            onClick={() => setShowGexLines((v) => !v)}
            style={{
              fontSize: '0.68rem',
              padding: '0.24rem 0.52rem',
              borderColor: showGexLines ? 'rgba(192,132,252,0.65)' : undefined,
              color: showGexLines ? '#d8b4fe' : undefined,
              background: showGexLines ? 'rgba(192,132,252,0.14)' : undefined,
            }}
            title="Toggle Call Wall, Put Wall, Zero Gamma/Flip & Max Pain horizontal dealer levels on the chart"
          >
            🧱 GEX Walls{inGridGexCount + outOfGridGex.above.length + outOfGridGex.below.length > 0 ? ` (${inGridGexCount}/${inGridGexCount + outOfGridGex.above.length + outOfGridGex.below.length})` : ''} {showGexLines ? 'ON' : 'OFF'}
          </button>
        </div>

        <div className="fp-zoom-group" data-testid="fp-candle-zoom-controls">
          {visCandles.length > 16 && (
            <>
              <button
                type="button"
                className="fp-zoom-btn"
                title="Scroll to Market Open (09:30 ET)"
                onClick={() => {
                  if (gridScrollRef.current) gridScrollRef.current.scrollTo({ left: 0, behavior: 'smooth' });
                }}
              >
                ⏮ Open
              </button>
              <button
                type="button"
                className="fp-zoom-btn"
                title="Scroll to Midday Session"
                onClick={() => {
                  if (gridScrollRef.current) {
                    const el = gridScrollRef.current;
                    el.scrollTo({ left: Math.max(0, (el.scrollWidth - el.clientWidth) / 2), behavior: 'smooth' });
                  }
                }}
              >
                Midday
              </button>
              <button
                type="button"
                className="fp-zoom-btn"
                title="Scroll to Latest Candle"
                onClick={() => {
                  if (gridScrollRef.current) {
                    const el = gridScrollRef.current;
                    el.scrollTo({ left: el.scrollWidth, behavior: 'smooth' });
                  }
                }}
              >
                Latest ⏭
              </button>
            </>
          )}
          <button
            type="button"
            className="fp-zoom-btn"
            onClick={() => {
              const step = totalCandles > 40 ? 12 : 4;
              const next = Math.max(6, effCount - step);
              setFullDayMode(false);
              setVisibleCandles(next);
            }}
            disabled={effCount <= 6}
          >
            <ZoomIn size={11} /> Bars−
          </button>
          <button
            type="button"
            className="fp-zoom-btn"
            onClick={() => {
              const step = totalCandles > 40 ? 12 : 4;
              const next = Math.min(totalCandles || 78, effCount + step);
              setVisibleCandles(next);
              if (next >= totalCandles) setFullDayMode(true);
            }}
            disabled={effCount >= totalCandles}
          >
            <ZoomOut size={11} /> Bars+
          </button>
          <button
            type="button"
            data-testid="fp-full-day-btn"
            className={`fp-zoom-btn ${fullDayMode || effCount >= totalCandles ? 'active' : ''}`}
            onClick={() => {
              setFullDayMode(true);
              setVisibleCandles(totalCandles || 78);
            }}
            title={`Show complete day (${visCandles[0]?.time_label || '09:30'}–${visCandles[visCandles.length - 1]?.time_label || 'Close'})`}
          >
            📅 Full Day ({totalCandles})
          </button>
        </div>
      </div>

      {/* Crosshair Cell Telemetry Strip */}
      <div className="fp-hover-bar">
        {hoveredCell ? (
          <>
            <span style={{ color: '#38bdf8', fontWeight: 900 }}>
              {hoveredCell.timeLabel} @ ${Number(hoveredCell.price).toFixed(2)}
            </span>
            <span>
              Bid <strong style={{ color: '#fda4af' }}>{fmtVol(hoveredCell.bid)}</strong> × Ask{' '}
              <strong style={{ color: '#6ee7b7' }}>{fmtVol(hoveredCell.ask)}</strong>
            </span>
            <span>
              Cell Δ{' '}
              <strong style={{ color: hoveredCell.delta >= 0 ? '#34d399' : '#fb7185' }}>
                {hoveredCell.delta >= 0 ? '+' : ''}
                {fmtVol(hoveredCell.delta)}
              </strong>{' '}
              ({hoveredCell.pctOfBar}% bar vol)
            </span>
            <span>
              {hoveredCell.buyImb && <span className="fp-imb-buy" style={{ marginRight: 4 }}>BUY IMB</span>}
              {hoveredCell.sellImb && <span className="fp-imb-sell" style={{ marginRight: 4 }}>SELL IMB</span>}
              {hoveredCell.isPoc && <span style={{ color: '#fbbf24', fontWeight: 800, marginRight: 4 }}>BAR POC</span>}
              {hoveredCell.markLabels?.length > 0 && (
                <span style={{ color: '#fde68a', fontWeight: 800, marginRight: 4 }}>{hoveredCell.markLabels.join(' · ')}</span>
              )}
              {hoveredCell.levelLabels?.length > 0 && (
                <span style={{ color: '#c4b5fd' }}>{hoveredCell.levelLabels.join(' · ')}</span>
              )}
              {hoveredCell.icebergLabel && (
                <span style={{ color: '#22d3ee', fontWeight: 800, marginLeft: 4 }}>{hoveredCell.icebergLabel}</span>
              )}
            </span>
          </>
        ) : (
          <>
            <span style={{ color: '#94a3b8' }}>
              Hover or click any on-chart badge (Imbalance, Trap, Absorption, Divergence, Unfinished) for forensic detail
            </span>
            <span style={{ color: '#64748b' }}>
              CW Call Wall · PW Put Wall · MP Max Pain · 21H/21P/21L 21D VA
            </span>
          </>
        )}
      </div>

      {(showOnChartMarks || showIcebergLines) && (
        <div className="fp-chart-legend">
          {showOnChartMarks && (
            <>
              <span style={{ color: '#34d399' }}>🟢 IMB+ / Zone = Stacked Buy Support</span>
              <span style={{ color: '#fda4af' }}>🔴 IMB− / Zone = Stacked Sell Resistance</span>
              <span style={{ color: '#d8b4fe' }}>🪤 TRAP = Trapped Reversal</span>
              <span style={{ color: '#fde68a' }}>🛡️ ABS = Passive Absorption</span>
              <span style={{ color: '#f9a8d4' }}>⚡ DIV = Delta Divergence</span>
              <span style={{ color: '#fdba74' }}>⚠ UNF = Unfinished Auction Magnet</span>
            </>
          )}
          {showIcebergLines && (
            <>
              <span style={{ color: '#22d3ee' }}>🧊 Cyan Floor Line = Bid Iceberg Support</span>
              <span style={{ color: '#fb7185' }}>🧱 Rose Ceiling Line = Ask Iceberg Resistance</span>
              <span style={{ color: '#fbbf24' }}>┄ Dashed = Broken / Squeezed (BRK / SQZ)</span>
            </>
          )}
          {showGexLines && (
            <>
              <span style={{ color: '#fb923c' }}>🧱 Orange = Call Wall</span>
              <span style={{ color: '#34d399' }}>🛡️ Emerald = Put Wall</span>
              <span style={{ color: '#c084fc' }}>⚡ Purple = Zero γ / Flip</span>
              <span style={{ color: '#cbd5e1' }}>🧲 Slate = Max Pain</span>
            </>
          )}
        </div>
      )}

      {/* Scrollable Footprint Cluster Grid */}
      <div ref={gridScrollRef} className="fp-grid-scroll" onMouseLeave={() => setHoveredCell(null)}>
        <div className="fp-grid-table" style={{ minWidth: `${minTableW}px`, width: '100%' }}>
          {/* Above-Grid Out-of-Range GEX / Dealer Walls Bar */}
          {showGexLines && outOfGridGex.above.length > 0 && (
            <div
              data-testid="fp-gex-boundary-above"
              className="fp-gex-boundary-bar"
              style={{ borderBottom: '1px solid rgba(251, 146, 60, 0.35)' }}
            >
              <span style={{ color: '#94a3b8', fontWeight: 800 }}>↑ ABOVE GRID:</span>
              {outOfGridGex.above.map((w) => (
                <button
                  key={w.kind}
                  type="button"
                  onClick={() => onInspectSignal?.({
                    key: w.kind,
                    side: w.kind === 'CALL_WALL' ? 'BEARISH' : w.kind === 'PUT_WALL' ? 'BULLISH' : 'NEUTRAL',
                    label: `${w.label} ($${w.price.toFixed(2)})`,
                    price: w.price,
                    time_label: `${w.distPct >= 0 ? '+' : ''}${w.distPct.toFixed(1)}% vs Spot`,
                    detail: `${w.label} at $${w.price.toFixed(2)} (${w.distPct >= 0 ? '+' : ''}${w.distPct.toFixed(1)}% from spot $${spot.toFixed(2)})${w.intra ? ` · Live Intraday Vol Wall $${w.intra.toFixed(2)}` : ''}${w.trend ? ` · Trend: ${w.trend}` : ''}`,
                  })}
                  style={{
                    color: w.color,
                    background: w.bg,
                    border: `1px solid ${w.color}66`,
                    borderRadius: '5px',
                    padding: '1px 7px',
                    fontWeight: 900,
                    fontSize: '0.62rem',
                    fontFamily: 'monospace',
                    cursor: 'pointer',
                  }}
                >
                  {w.label} ${w.price.toFixed(2)} ({w.distPct >= 0 ? '+' : ''}{w.distPct.toFixed(1)}%){w.trendArrow ? ` ${w.trendArrow}` : ''}
                </button>
              ))}
            </div>
          )}
          {/* Above-Grid Out-of-Range Icebergs Bar */}
          {showIcebergLines && outOfGridIcebergs.above.length > 0 && (
            <div
              data-testid="fp-iceberg-boundary-above"
              className="fp-gex-boundary-bar"
              style={{ borderBottom: '1px solid rgba(34, 211, 238, 0.35)' }}
            >
              <span style={{ color: '#94a3b8', fontWeight: 800 }}>↑ ICE ABOVE GRID:</span>
              {outOfGridIcebergs.above.map((ic, ii) => {
                const isB = ic.side === 'BID_ICEBERG';
                const col = isB ? '#22d3ee' : '#fb7185';
                const stTag = ic.broken ? (isB ? ' · BRK' : ' · SQZ') : '';
                return (
                  <button
                    key={`${ic.side}-${ic.price}-${ii}`}
                    type="button"
                    onClick={() => onInspectSignal?.({
                      key: ic.side,
                      side: isB ? 'BULLISH' : 'BEARISH',
                      label: `${isB ? '🧊 BID ICEBERG' : '🧱 ASK ICEBERG'} (T${ic.tier})`,
                      price: ic.price,
                      time_label: ic.broken ? (isB ? 'BROKEN' : 'SQUEEZED') : 'HOLDING',
                      detail: ic.interpretation || `${ic.side_label} @ $${Number(ic.price).toFixed(2)}`,
                    })}
                    style={{
                      color: col,
                      background: isB ? 'rgba(7,30,43,0.92)' : 'rgba(43,12,24,0.92)',
                      border: `1px ${ic.broken ? 'dashed' : 'solid'} ${col}77`,
                      borderRadius: '5px',
                      padding: '1px 7px',
                      fontWeight: 900,
                      fontSize: '0.62rem',
                      fontFamily: 'monospace',
                      opacity: ic.broken ? 0.78 : 1,
                      cursor: 'pointer',
                    }}
                  >
                    {isB ? 'BID' : 'ASK'} ${Number(ic.price).toFixed(2)} · T{ic.tier} · {ic.confidence}%{stTag}
                  </button>
                );
              })}
            </div>
          )}
          {/* Sticky Top Candle Header */}
          <div className="fp-grid-row fp-grid-header" style={{ gridTemplateColumns: gridCols }}>
          <div className="fp-price-col" style={{ color: '#7dd3fc' }}>
            <span>PRICE</span>
            <span style={{ fontSize: '0.54rem', color: '#64748b' }}>VW/GEX</span>
          </div>
          {visCandles.map((cdl) => {
            const isUp = cdl.close >= cdl.open;
            const isFoc = focusedCandleIdx === cdl.candle_idx;
            const isForming = Boolean(lbt?.is_forming_bar && cdl.candle_idx === lastGlobalIdx);
            const cSigs = signalsByCandle[cdl.candle_idx] || [];
            return (
              <div
                key={cdl.candle_idx}
                className={isFoc ? 'fp-col-focused' : ''}
                style={{
                  padding: '0.25rem 0.3rem',
                  borderRight: '1px solid rgba(30,41,59,0.8)',
                  display: 'flex',
                  flexDirection: 'column',
                  alignItems: 'center',
                  gap: '1px',
                  background: isForming ? 'rgba(16, 185, 129, 0.1)' : undefined,
                }}
              >
                <div style={{ display: 'flex', alignItems: 'center', gap: '4px' }}>
                  {isForming && <span className="fp-live-dot" style={{ width: 5, height: 5 }} title="Forming Live Candle" />}
                  <span style={{ color: isUp ? '#34d399' : '#fb7185', fontWeight: 900 }}>{cdl.time_label}</span>
                  <span style={{ fontSize: '0.56rem', color: isUp ? '#10b981' : '#f43f5e' }}>
                    {isUp ? '▲' : '▼'}
                  </span>
                </div>
                <div style={{ fontSize: '0.56rem', color: '#94a3b8' }}>
                  C:${cdl.close.toFixed(2)} · P:${cdl.poc_price.toFixed(2)}
                </div>
                {showOnChartMarks && cdl.combat_tag && (
                  <span
                    style={{
                      fontSize: '0.5rem',
                      fontWeight: 900,
                      padding: '0 4px',
                      borderRadius: '3px',
                      color: cdl.combat_tag === 'LIFT' || cdl.combat_tag === 'ABS+' ? '#34d399' : '#fda4af',
                      background: cdl.combat_tag === 'ABS+' || cdl.combat_tag === 'ABS−' ? 'rgba(34,211,238,0.16)' : (cdl.combat_tag === 'LIFT' ? 'rgba(16,185,129,0.18)' : 'rgba(244,63,94,0.18)'),
                      border: '1px solid rgba(148,163,184,0.28)',
                    }}
                    title={cdl.combat_tag === 'LIFT' ? 'Aggressive Buyers Lifting Offers' : cdl.combat_tag === 'HIT' ? 'Aggressive Sellers Hitting Bids' : cdl.combat_tag === 'ABS+' ? 'Hidden Buyer Absorbing Sells' : 'Hidden Seller Absorbing Buys'}
                  >
                    {cdl.combat_tag}
                  </span>
                )}
                {cSigs.length > 0 && (
                  <div className="fp-onchart-badges-row">
                    {cSigs.slice(0, 2).map((sg, sgi) => {
                      const tag = signalShortTag(sg.key);
                      return (
                        <button
                          key={sgi}
                          type="button"
                          className="fp-onchart-badge"
                          style={{ color: tag.color, background: tag.bg, borderColor: `${tag.color}66` }}
                          onClick={(e) => {
                            e.stopPropagation();
                            onInspectSignal?.(sg);
                          }}
                          title={`${sg.label} (${sg.time_label} @ $${Number(sg.price).toFixed(2)}): ${sg.detail}`}
                        >
                          {tag.short}
                        </button>
                      );
                    })}
                  </div>
                )}
              </div>
            );
          })}
          <div style={{ padding: '0.25rem 0.45rem', color: '#cbd5e1', display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
            <span>SESS VOL</span>
            <span style={{ color: '#fbbf24', fontSize: '0.58rem' }}>VPOC ${fp.session_vpoc}</span>
          </div>
        </div>

        {/* ATR-Binned Price Rows */}
        {pricesDesc.map((px, rIdx) => {
          const sp = sessionProfile[rIdx] || {};
          const isSpotRow = Math.abs(px - spot) <= binStep * 0.55;
          const isVpoc = Boolean(sp.is_vpoc);
          const isVwap = Boolean(sp.is_vwap);
          const inVa = Boolean(sp.in_va);
          const extraLvls = rowLevelsMap[rIdx] || [];
          const hasWall = extraLvls.some((l) => l.kind === 'CALL_WALL' || l.kind === 'PUT_WALL');
          const gexItems = showGexLines ? (gexRowMap[rIdx] || []) : [];
          const primaryGex = gexItems[0] || null;
          const zoneSide = zoneRailMap[rIdx];
          const iceSlot = showIcebergLines ? (icebergRowMap[rIdx] || {}) : {};
          const askIce = iceSlot.ask || null;
          const bidIce = iceSlot.bid || null;
          const hasAnyIce = Boolean(askIce || bidIce);
          const iceRailColor = bidIce && !bidIce.broken ? '#22d3ee' : (askIce && !askIce.broken ? '#fb7185' : (bidIce ? '#22d3ee' : (askIce ? '#fb7185' : null)));
          const iceRowCls =
            bidIce && !bidIce.broken && askIce && !askIce.broken
              ? 'fp-row-ice-both'
              : bidIce && !bidIce.broken
              ? 'fp-row-ice-bid'
              : askIce && !askIce.broken
              ? 'fp-row-ice-ask'
              : '';
          const formatIceTag = (ic) => {
            const isB = ic.side === 'BID_ICEBERG';
            const tierLbl = `T${ic.tier || 1}`;
            const metric =
              ic.tier === 1
                ? (ic.hold_ratio_pct != null ? `${ic.hold_ratio_pct}% held` : (ic.hidden_multiple ? `${ic.hidden_multiple}x` : ''))
                : (ic.touches ? `${ic.defended}/${ic.touches} def` : '');
            const brkSuffix = ic.broken ? (isB ? ' · BRK' : ' · SQZ') : '';
            const extraSuffix = ic.extraCount > 0 ? ` (+${ic.extraCount})` : '';
            return `${isB ? '🧊 BID ICE' : '🧱 ASK ICE'} $${Number(ic.price).toFixed(2)} · ${tierLbl}${metric ? ` · ${metric}` : ''} · ${ic.confidence}%${brkSuffix}${extraSuffix}`;
          };
          const combinedIceLabel = [askIce ? formatIceTag(askIce) : null, bidIce ? formatIceTag(bidIce) : null].filter(Boolean).join(' | ');
          const renderIceOverlay = (ic) => {
            const isB = ic.side === 'BID_ICEBERG';
            const broken = Boolean(ic.broken);
            const notionalM = Number(ic.notional_m || (Number(ic.notional_usd || 0) / 1_000_000) || 0);
            const isStrong =
              !broken &&
              (Number(ic.confidence || 0) >= 80 ||
                Number(ic.hidden_multiple || 0) >= 3 ||
                notionalM >= 5.0);
            const thickness = isStrong ? 2.5 : 2;
            const col = isB ? '#22d3ee' : '#fb7185';
            const stLabel = broken ? (isB ? 'BROKEN' : 'BROKEN_SQUEEZE') : 'HOLDING';
            return (
              <div
                key={ic.side}
                className="fp-iceberg-overlay"
                style={{
                  alignItems: isB ? 'flex-end' : 'flex-start',
                  opacity: broken ? 0.78 : 1,
                }}
              >
                <div
                  className="fp-iceberg-hline-bar"
                  style={
                    isB
                      ? {
                          bottom: 0,
                          borderBottom: `${thickness}px ${broken ? 'dashed' : 'solid'} ${col}`,
                          boxShadow: broken ? 'none' : '0 0 8px rgba(34,211,238,0.75)',
                        }
                      : {
                          top: 0,
                          borderTop: `${thickness}px ${broken ? 'dashed' : 'solid'} ${col}`,
                          boxShadow: broken ? 'none' : '0 0 8px rgba(251,113,133,0.75)',
                        }
                  }
                />
                <button
                  type="button"
                  data-testid={`fp-iceberg-line-tag-${ic.side}-${broken ? 'broken' : 'holding'}`}
                  className={`fp-iceberg-line-tag ${isB ? 'bid' : 'ask'}${broken ? ' broken' : ''}`}
                  onClick={(e) => {
                    e.stopPropagation();
                    const detailParts = [
                      `${isB ? 'Bid Iceberg Support (Hidden Institutional Buyer)' : 'Ask Iceberg Resistance (Hidden Institutional Seller)'} at $${Number(ic.price).toFixed(2)}`,
                      ic.tier === 1 ? 'Tier 1: Institutional Tick Tape' : 'Tier 2: Multi-Bar ATR Cluster',
                      ic.hidden_multiple ? `Hidden Size Multiple: ${ic.hidden_multiple}x vs displayed clip` : null,
                      notionalM > 0 ? `Notional Absorbed: $${notionalM.toFixed(2)}M` : null,
                      ic.hold_ratio_pct != null ? `Barrier Hold Proof: ${ic.hold_ratio_pct}% (${ic.barrier_holds}/${ic.barrier_tests} waves)` : null,
                      ic.absorbing_pct != null ? `Absorbed Flow: ${ic.absorbing_pct}%` : null,
                      ic.touches ? `Cluster Defense: ${ic.defended}/${ic.touches} touches held` : null,
                      `Confidence: ${ic.confidence}% · Status: ${stLabel}`,
                      ic.interpretation || null,
                    ].filter(Boolean);
                    onInspectSignal?.({
                      key: ic.side,
                      side: isB ? 'BULLISH' : 'BEARISH',
                      label: `${isB ? '🧊 BID ICEBERG SUPPORT' : '🧱 ASK ICEBERG RESISTANCE'} (${ic.tier === 1 ? 'Live Tick Tape' : 'ATR Cluster'})`,
                      price: ic.price,
                      time_label: stLabel,
                      detail: detailParts.join(' · '),
                    });
                  }}
                  title={`${ic.side_label || (isB ? 'Bid Iceberg Support' : 'Ask Iceberg Resistance')} @ $${Number(ic.price).toFixed(2)} — ${stLabel} — click for forensic detail`}
                >
                  {formatIceTag(ic)}
                </button>
              </div>
            );
          };
          const rowIcePriceAttr = askIce && bidIce
            ? `${Number(askIce.price).toFixed(2)},${Number(bidIce.price).toFixed(2)}`
            : (askIce ? Number(askIce.price).toFixed(2) : (bidIce ? Number(bidIce.price).toFixed(2) : undefined));

          return (
            <div
              key={rIdx}
              className={`fp-grid-row fp-grid-data-row ${iceRowCls}`}
              data-iceberg-price={rowIcePriceAttr}
              style={{
                gridTemplateColumns: gridCols,
                paddingTop: askIce && primaryGex ? '31px' : (askIce || primaryGex ? '16px' : undefined),
                paddingBottom: bidIce ? '16px' : undefined,
                borderTop: isSpotRow ? '1px solid rgba(56,189,248,0.65)' : undefined,
                borderBottom: isVwap
                  ? '1.5px solid rgba(20,184,166,0.85)'
                  : undefined,
                boxShadow: iceRailColor ? `inset 3px 0 0 ${iceRailColor}` : (primaryGex ? `inset 3px 0 0 ${primaryGex.color}` : undefined),
              }}
            >
              {/* Full-Width Horizontal GEX / Dealer Wall Line & Right Sticky Pill */}
              {primaryGex && (
                <div
                  className="fp-gex-overlay"
                  style={askIce ? { top: '15px' } : undefined}
                >
                  <div
                    className="fp-gex-hline-bar"
                    style={{
                      borderTop: `2px ${primaryGex.kind === 'ZERO_GAMMA' || primaryGex.kind === 'MAX_PAIN' ? 'dashed' : 'solid'} ${primaryGex.color}`,
                      boxShadow: `0 0 7px ${primaryGex.color}66`,
                    }}
                  />
                  <button
                    type="button"
                    data-testid={`fp-gex-line-tag-${primaryGex.kind}`}
                    className="fp-gex-line-tag"
                    style={{
                      color: primaryGex.color,
                      background: primaryGex.bg,
                      border: `1px solid ${primaryGex.color}88`,
                      boxShadow: `0 0 8px ${primaryGex.color}44`,
                    }}
                    onClick={(e) => {
                      e.stopPropagation();
                      const textSummary = gexItems
                        .map((w) => `${w.label} $${w.price.toFixed(2)} (${w.distPct >= 0 ? '+' : ''}${w.distPct.toFixed(1)}% vs spot)${w.trend ? ` · ${w.trend}` : ''}${w.intra ? ` · Live Vol $${w.intra.toFixed(2)}` : ''}`)
                        .join(' | ');
                      onInspectSignal?.({
                        key: primaryGex.kind,
                        side: primaryGex.kind === 'CALL_WALL' ? 'BEARISH' : primaryGex.kind === 'PUT_WALL' ? 'BULLISH' : 'NEUTRAL',
                        label: `🧱 ${gexItems.map((w) => w.label).join(' / ')} @ $${primaryGex.price.toFixed(2)}`,
                        price: primaryGex.price,
                        time_label: 'DEALER WALL',
                        detail: textSummary,
                      });
                    }}
                    title={gexItems.map((w) => `${w.label} $${w.price.toFixed(2)}`).join(' · ')}
                  >
                    {gexItems.map((w) => `${w.short} $${w.price.toFixed(2)}${w.trendArrow ? w.trendArrow : ''}`).join(' · ')}
                  </button>
                </div>
              )}
              {/* Full-Width Horizontal Iceberg Lines (Ask on top, Bid on bottom) */}
              {askIce && renderIceOverlay(askIce)}
              {bidIce && renderIceOverlay(bidIce)}
              {/* Sticky Price Rail */}
              <div
                className="fp-price-col"
                style={{
                  color: iceRailColor || (isSpotRow ? '#38bdf8' : isVpoc ? '#fbbf24' : inVa ? '#cbd5e1' : '#64748b'),
                  background: hasAnyIce
                    ? (bidIce && !askIce ? '#0b2231' : (askIce && !bidIce ? '#25101b' : '#181829'))
                    : (isVpoc ? '#1f1a0c' : '#0a101d'),
                  zIndex: 5,
                }}
              >
                <span>${Number(px).toFixed(2)}</span>
                <span style={{ fontSize: '0.52rem', display: 'flex', alignItems: 'center', gap: '2px' }}>
                  {hasAnyIce && (
                    <span
                      className="fp-lvl-badge"
                      title={combinedIceLabel}
                      style={{
                        color: iceRailColor,
                        border: `1px ${((bidIce && bidIce.broken) || (askIce && askIce.broken)) && !((bidIce && !bidIce.broken) || (askIce && !askIce.broken)) ? 'dashed' : 'solid'} ${iceRailColor}88`,
                        background: `${iceRailColor}22`,
                      }}
                    >
                      {bidIce && askIce ? '🧊🧱' : bidIce ? '🧊' : '🧱'}
                    </span>
                  )}
                  {isVpoc && <span style={{ color: '#fbbf24' }}>VPOC</span>}
                  {isVwap && <span style={{ color: '#5eead4' }}>VW</span>}
                  {zoneSide && (
                    <span
                      className="fp-lvl-badge"
                      title={`Active Projected Stacked ${zoneSide} Imbalance Zone`}
                      style={{
                        color: zoneSide === 'BUY' ? '#34d399' : '#fda4af',
                        border: `1px solid ${zoneSide === 'BUY' ? 'rgba(16,185,129,0.6)' : 'rgba(244,63,94,0.6)'}`,
                        background: zoneSide === 'BUY' ? 'rgba(16,185,129,0.18)' : 'rgba(244,63,94,0.18)',
                      }}
                    >
                      {zoneSide === 'BUY' ? 'IMB+' : 'IMB−'}
                    </span>
                  )}
                  {extraLvls.map((lv, li) => (
                    <span
                      key={li}
                      className="fp-lvl-badge"
                      title={`${lv.label}: $${lv.price}`}
                      style={{
                        color: lv.color,
                        border: `1px solid ${lv.color}66`,
                        background: `${lv.color}1a`,
                      }}
                    >
                      {shortLevelCode(lv.kind)}
                    </span>
                  ))}
                  {inVa && !isVpoc && !zoneSide && extraLvls.length === 0 && <span style={{ color: '#38bdf8' }}>│</span>}
                </span>
              </div>

              {/* Candle Cluster Cells */}
              {visCandles.map((cdl) => {
                const cell = (cdl.cells || [])[rIdx];
                const isFoc = focusedCandleIdx === cdl.candle_idx;
                const cellMarks = cellMarkersMap[`${cdl.candle_idx}:${rIdx}`] || [];
                const projZone = zoneCellMap[`${cdl.candle_idx}:${rIdx}`];
                const zoneCls = projZone === 'BUY' ? 'fp-zone-buy' : projZone === 'SELL' ? 'fp-zone-sell' : '';

                if (!cell) {
                  return (
                    <div
                      key={cdl.candle_idx}
                      className={`fp-cell ${isFoc ? 'fp-col-focused' : ''} ${zoneCls}`}
                      style={{ justifyContent: 'center', color: projZone ? '#64748b' : '#1e293b' }}
                    >
                      ·
                    </div>
                  );
                }

                const dPos = cell.delta >= 0;
                const heatAlpha = Math.min(0.45, 0.1 + cell.vol_rel * 0.34);
                const bg =
                  cellMode === 'DELTA'
                    ? dPos
                      ? `rgba(16, 185, 129, ${heatAlpha})`
                      : `rgba(244, 63, 94, ${heatAlpha})`
                    : cell.in_body
                    ? cdl.close >= cdl.open
                      ? 'rgba(16, 185, 129, 0.08)'
                      : 'rgba(244, 63, 94, 0.08)'
                    : 'transparent';

                const primaryMarkTag = cellMarks.length > 0 ? signalShortTag(cellMarks[0].key) : null;
                const markKindCls =
                  primaryMarkTag?.kind === 'trap'
                    ? 'fp-cell-trap'
                    : primaryMarkTag?.kind === 'absorb'
                    ? 'fp-cell-absorb'
                    : primaryMarkTag?.kind === 'div'
                    ? 'fp-cell-div'
                    : primaryMarkTag?.kind === 'unf'
                    ? 'fp-cell-unf'
                    : '';

                const cls = [
                  'fp-cell',
                  cell.is_poc ? 'fp-cell-poc' : '',
                  cell.stacked_buy ? 'fp-stacked-buy' : '',
                  cell.stacked_sell ? 'fp-stacked-sell' : '',
                  markKindCls,
                  zoneCls,
                  isFoc ? 'fp-col-focused' : '',
                ]
                  .filter(Boolean)
                  .join(' ');

                return (
                  <div
                    key={cdl.candle_idx}
                    className={cls}
                    style={{
                      background: bg,
                      borderLeft: cell.in_body
                        ? `2.5px solid ${cdl.close >= cdl.open ? '#10b981' : '#f43f5e'}`
                        : '1px solid rgba(100,116,139,0.25)',
                    }}
                    onMouseEnter={() =>
                      setHoveredCell({
                        price: px,
                        timeLabel: cdl.time_label,
                        bid: cell.bid,
                        ask: cell.ask,
                        delta: cell.delta,
                        total: cell.total,
                        buyImb: Boolean(cell.buy_imb),
                        sellImb: Boolean(cell.sell_imb),
                        isPoc: Boolean(cell.is_poc),
                        pctOfBar: cdl.volume > 0 ? ((cell.total / cdl.volume) * 100).toFixed(1) : '0.0',
                        levelLabels: extraLvls.map((lv) => `${lv.label} $${lv.price}`),
                        icebergLabel: combinedIceLabel || null,
                        markLabels: cellMarks.map((m) => m.label),
                      })
                    }
                    title={`${cdl.time_label} @ $${Number(px).toFixed(2)} | Bid: ${cell.bid.toLocaleString()} | Ask: ${cell.ask.toLocaleString()} | Delta: ${cell.delta >= 0 ? '+' : ''}${cell.delta.toLocaleString()}${cellMarks.length ? ' | ' + cellMarks.map((m) => m.label).join(', ') : ''}`}
                  >
                    {cellMode === 'BID_ASK' ? (
                      <>
                        <span className={`fp-bid ${cell.sell_imb ? 'fp-imb-sell' : ''}`}>{fmtVol(cell.bid)}</span>
                        {primaryMarkTag ? (
                          <button
                            type="button"
                            className="fp-cell-marker"
                            style={{ color: primaryMarkTag.color, background: primaryMarkTag.bg, borderColor: `${primaryMarkTag.color}88` }}
                            onClick={(e) => {
                              e.stopPropagation();
                              onInspectSignal?.(cellMarks[0]);
                            }}
                            title={cellMarks.map((m) => `${m.label}: ${m.detail}`).join('\n')}
                          >
                            {primaryMarkTag.short}
                          </button>
                        ) : (
                          <span style={{ color: '#475569', fontSize: '0.55rem' }}>×</span>
                        )}
                        <span className={`fp-ask ${cell.buy_imb ? 'fp-imb-buy' : ''}`}>{fmtVol(cell.ask)}</span>
                      </>
                    ) : cellMode === 'DELTA' ? (
                      <div style={{ width: '100%', display: 'flex', alignItems: 'center', justifyContent: 'center', gap: '3px' }}>
                        <span style={{ fontWeight: 900, color: dPos ? '#6ee7b7' : '#fda4af' }}>
                          {cell.delta >= 0 ? '+' : ''}{fmtVol(cell.delta)}
                        </span>
                        {primaryMarkTag && (
                          <button
                            type="button"
                            className="fp-cell-marker"
                            style={{ color: primaryMarkTag.color, background: primaryMarkTag.bg }}
                            onClick={(e) => {
                              e.stopPropagation();
                              onInspectSignal?.(cellMarks[0]);
                            }}
                          >
                            {primaryMarkTag.short}
                          </button>
                        )}
                      </div>
                    ) : (
                      <>
                        <span style={{ color: '#cbd5e1', fontWeight: 700 }}>{fmtVol(cell.total)}</span>
                        {primaryMarkTag && (
                          <button
                            type="button"
                            className="fp-cell-marker"
                            style={{ color: primaryMarkTag.color, background: primaryMarkTag.bg }}
                            onClick={(e) => {
                              e.stopPropagation();
                              onInspectSignal?.(cellMarks[0]);
                            }}
                          >
                            {primaryMarkTag.short}
                          </button>
                        )}
                        <span style={{ fontWeight: 800, color: dPos ? '#34d399' : '#fb7185' }}>
                          {cell.delta >= 0 ? '+' : ''}{fmtVol(cell.delta)}
                        </span>
                      </>
                    )}
                  </div>
                );
              })}

              {/* Right Session Volume + Delta Rail */}
              <div
                className="fp-session-rail"
                style={iceRailColor ? { borderRight: `3px solid ${iceRailColor}` } : undefined}
              >
                <div
                  style={{
                    height: '12px',
                    width: `${Math.max(4, Math.round((sp.vol_rel || 0) * 68))}px`,
                    background: isVpoc
                      ? '#f59e0b'
                      : sp.delta >= 0
                      ? 'rgba(16,185,129,0.58)'
                      : 'rgba(244,63,94,0.58)',
                    borderRadius: '2px',
                  }}
                />
                <span style={{ fontSize: '0.58rem', color: isVpoc ? '#fbbf24' : '#94a3b8', marginLeft: 'auto', fontWeight: isVpoc ? 900 : 600 }}>
                  {sp.total_vol > 0 ? fmtVol(sp.total_vol) : ''}
                </span>
              </div>
            </div>
          );
        })}

        {/* Below-Grid Out-of-Range Icebergs Bar */}
        {showIcebergLines && outOfGridIcebergs.below.length > 0 && (
          <div
            data-testid="fp-iceberg-boundary-below"
            className="fp-gex-boundary-bar"
            style={{ borderTop: '1px solid rgba(34, 211, 238, 0.35)' }}
          >
            <span style={{ color: '#94a3b8', fontWeight: 800 }}>↓ ICE BELOW GRID:</span>
            {outOfGridIcebergs.below.map((ic, ii) => {
              const isB = ic.side === 'BID_ICEBERG';
              const col = isB ? '#22d3ee' : '#fb7185';
              const stTag = ic.broken ? (isB ? ' · BRK' : ' · SQZ') : '';
              return (
                <button
                  key={`${ic.side}-${ic.price}-${ii}`}
                  type="button"
                  onClick={() => onInspectSignal?.({
                    key: ic.side,
                    side: isB ? 'BULLISH' : 'BEARISH',
                    label: `${isB ? '🧊 BID ICEBERG' : '🧱 ASK ICEBERG'} (T${ic.tier})`,
                    price: ic.price,
                    time_label: ic.broken ? (isB ? 'BROKEN' : 'SQUEEZED') : 'HOLDING',
                    detail: ic.interpretation || `${ic.side_label} @ $${Number(ic.price).toFixed(2)}`,
                  })}
                  style={{
                    color: col,
                    background: isB ? 'rgba(7,30,43,0.92)' : 'rgba(43,12,24,0.92)',
                    border: `1px ${ic.broken ? 'dashed' : 'solid'} ${col}77`,
                    borderRadius: '5px',
                    padding: '1px 7px',
                    fontWeight: 900,
                    fontSize: '0.62rem',
                    fontFamily: 'monospace',
                    opacity: ic.broken ? 0.78 : 1,
                    cursor: 'pointer',
                  }}
                >
                  {isB ? 'BID' : 'ASK'} ${Number(ic.price).toFixed(2)} · T{ic.tier} · {ic.confidence}%{stTag}
                </button>
              );
            })}
          </div>
        )}

        {/* Below-Grid Out-of-Range GEX / Dealer Walls Bar */}
        {showGexLines && outOfGridGex.below.length > 0 && (
          <div
            data-testid="fp-gex-boundary-below"
            className="fp-gex-boundary-bar"
            style={{ borderTop: '1px solid rgba(52, 211, 153, 0.35)' }}
          >
            <span style={{ color: '#94a3b8', fontWeight: 800 }}>↓ BELOW GRID:</span>
            {outOfGridGex.below.map((w) => (
              <button
                key={w.kind}
                type="button"
                onClick={() => onInspectSignal?.({
                  key: w.kind,
                  side: w.kind === 'CALL_WALL' ? 'BEARISH' : w.kind === 'PUT_WALL' ? 'BULLISH' : 'NEUTRAL',
                  label: `${w.label} ($${w.price.toFixed(2)})`,
                  price: w.price,
                  time_label: `${w.distPct >= 0 ? '+' : ''}${w.distPct.toFixed(1)}% vs Spot`,
                  detail: `${w.label} at $${w.price.toFixed(2)} (${w.distPct >= 0 ? '+' : ''}${w.distPct.toFixed(1)}% from spot $${spot.toFixed(2)})${w.intra ? ` · Live Intraday Vol Wall $${w.intra.toFixed(2)}` : ''}${w.trend ? ` · Trend: ${w.trend}` : ''}`,
                })}
                style={{
                  color: w.color,
                  background: w.bg,
                  border: `1px solid ${w.color}66`,
                  borderRadius: '5px',
                  padding: '1px 7px',
                  fontWeight: 900,
                  fontSize: '0.62rem',
                  fontFamily: 'monospace',
                  cursor: 'pointer',
                }}
              >
                {w.label} ${w.price.toFixed(2)} ({w.distPct >= 0 ? '+' : ''}{w.distPct.toFixed(1)}%){w.trendArrow ? ` ${w.trendArrow}` : ''}
              </button>
            ))}
          </div>
        )}

        {/* Synchronized Delta & CVD Summary Footer */}
        <div className="fp-grid-row fp-footer-row" style={{ gridTemplateColumns: gridCols }}>
          <div className="fp-price-col" style={{ color: '#cbd5e1', flexDirection: 'column', alignItems: 'flex-start', fontSize: '0.59rem' }}>
            <span>VOL / Δ</span>
            <span style={{ color: '#38bdf8' }}>Δ% / CVD</span>
          </div>
          {visCandles.map((cdl) => {
            const dPos = cdl.delta >= 0;
            const cPos = cdl.cum_delta >= 0;
            return (
              <div
                key={cdl.candle_idx}
                style={{
                  padding: '0.24rem 0.28rem',
                  borderRight: '1px solid rgba(30,41,59,0.8)',
                  display: 'flex',
                  flexDirection: 'column',
                  alignItems: 'center',
                  gap: '1px',
                  fontSize: '0.6rem',
                }}
              >
                <span style={{ color: '#94a3b8' }}>{fmtVol(cdl.volume)}</span>
                <span style={{ color: dPos ? '#34d399' : '#fb7185', fontWeight: 900 }}>
                  {cdl.delta >= 0 ? '+' : ''}{fmtVol(cdl.delta)} ({cdl.delta_pct >= 0 ? '+' : ''}{cdl.delta_pct}%)
                </span>
                <span style={{ color: cPos ? '#38bdf8' : '#fda4af', fontWeight: 800 }}>
                  CVD {cdl.cum_delta >= 0 ? '+' : ''}{fmtVol(cdl.cum_delta)}
                </span>
              </div>
            );
          })}
          <div style={{ padding: '0.24rem 0.45rem', display: 'flex', flexDirection: 'column', justifyContent: 'center', fontSize: '0.6rem' }}>
            <span style={{ color: '#e2e8f0', fontWeight: 800 }}>Vol {fmtVol(fp.session_vol)}</span>
            <span style={{ color: fp.net_delta >= 0 ? '#34d399' : '#fb7185', fontWeight: 900 }}>
              Net Δ {fp.net_delta >= 0 ? '+' : ''}{fmtVol(fp.net_delta)}
            </span>
          </div>
        </div>
        </div>
      </div>

      {/* Clickable Signals & Stacked Imbalance Strip */}
      {((fp.signals || []).length > 0 || (fp.stacked_zones || []).length > 0) && (
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.4rem', alignItems: 'center' }}>
          {(fp.signals || []).map((sig, si) => {
            const col = sig.side === 'BULLISH' ? '#34d399' : sig.side === 'BEARISH' ? '#fda4af' : '#fde68a';
            return (
              <button
                key={si}
                type="button"
                onClick={() => onInspectSignal?.(sig)}
                className="fp-pill"
                style={{ color: col, borderColor: `${col}55`, fontSize: '0.67rem', padding: '0.2rem 0.5rem' }}
                title={sig.detail}
              >
                {sig.side === 'BULLISH' ? '🟢' : sig.side === 'BEARISH' ? '🔴' : '⚠'} {sig.label} ({sig.time_label} · ${Number(sig.price).toFixed(2)})
              </button>
            );
          })}
        </div>
      )}
    </div>
  );
}

export default function FootprintScreener({
  onInspectDeepChart,
  onInspectMarketProfile,
  initialTicker,
  onClearInitialTicker,
}) {
  const [stocks, setStocks] = useState([]);
  const [posture, setPosture] = useState(null);
  const [liveMode, setLiveMode] = useState(null);
  const [lastUpdated, setLastUpdated] = useState(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);

  const [scanFilter, setScanFilter] = useState('ALL');
  const [biasFilter, setBiasFilter] = useState('ALL');
  const [searchQuery, setSearchQuery] = useState('');
  const [lookupInput, setLookupInput] = useState('');
  const [sortBy, setSortBy] = useState('of_score');
  const [liveAutoRefresh, setLiveAutoRefresh] = useState(true);
  const [countdownSec, setCountdownSec] = useState(30);
  const [flashMap, setFlashMap] = useState({});
  const [showInfoGuide, setShowInfoGuide] = useState(false);
  const prevStocksRef = useRef({});

  // Modal state
  const [activeTicker, setActiveTicker] = useState(null);
  const [detailData, setDetailData] = useState(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [timeframe, setTimeframe] = useState('15m');
  const [tickMult, setTickMult] = useState(1.0);
  const [imbRatio, setImbRatio] = useState(3.0);
  const [isFullChart, setIsFullChart] = useState(false);
  const [signalCallout, setSignalCallout] = useState(null);
  const [icebergRefreshing, setIcebergRefreshing] = useState(false);

  const refreshIcebergsOnly = async () => {
    if (!activeTicker) return;
    setIcebergRefreshing(true);
    try {
      const curSpot = Number(detailData?.footprint?.spot_price || detailData?.summary?.price || 0);
      const spotParam = curSpot > 0 ? `&spot=${encodeURIComponent(curSpot)}` : '';
      const res = await fetch(`/api/iceberg/detect?ticker=${encodeURIComponent(activeTicker)}&minutes=15${spotParam}`);
      if (res.ok) {
        const ice = await res.json();
        setDetailData((prev) => (prev && prev.footprint ? { ...prev, footprint: { ...prev.footprint, iceberg_detector: ice } } : prev));
      }
    } catch (_) {
    } finally {
      setIcebergRefreshing(false);
    }
  };

  const closeModal = () => {
    setActiveTicker(null);
    setIsFullChart(false);
    setSignalCallout(null);
  };

  useEffect(() => {
    if (!activeTicker) return;
    const onKeyDown = (e) => {
      if (e.key === 'Escape') {
        if (isFullChart) setIsFullChart(false);
        else closeModal();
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
      const res = await fetch(`/api/footprint/summary${forceRefresh ? '?refresh=true' : ''}`);
      if (res.ok) {
        const data = await res.json();
        const incoming = data.stocks || [];
        const prevMap = prevStocksRef.current || {};
        const nextFlashes = {};
        if (Object.keys(prevMap).length > 0) {
          incoming.forEach((s) => {
            const p = prevMap[s.ticker];
            if (!p) return;
            if (p.price !== s.price || p.net_delta !== s.net_delta || p.of_score !== s.of_score) {
              nextFlashes[s.ticker] = Number(s.net_delta || 0) >= Number(p.net_delta || 0) ? 'up' : 'dn';
            }
          });
        }
        const newPrev = {};
        incoming.forEach((s) => {
          newPrev[s.ticker] = { price: s.price, net_delta: s.net_delta, of_score: s.of_score };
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
      console.error('Failed loading Footprint screener:', err);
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

  const loadSingleFootprint = async (sym, tf = timeframe, tMult = tickMult, iRatio = imbRatio, showSpin = true) => {
    if (!sym) return;
    if (showSpin) setDetailLoading(true);
    try {
      const res = await fetch(
        `/api/footprint/stock_analysis?ticker=${encodeURIComponent(sym)}&timeframe=${encodeURIComponent(tf)}&tick_mult=${tMult}&imb_ratio=${iRatio}`
      );
      if (res.ok) {
        const json = await res.json();
        setDetailData(json);
      }
    } catch (err) {
      console.error('Failed loading Footprint detail:', err);
    } finally {
      if (showSpin) setDetailLoading(false);
    }
  };

  const openDetailModal = (ticker) => {
    const sym = String(ticker || '').toUpperCase().trim();
    if (!sym) return;
    setActiveTicker(sym);
    setSignalCallout(null);
    setDetailData(null);
    loadSingleFootprint(sym, timeframe, tickMult, imbRatio, true);
  };

  useEffect(() => {
    if (initialTicker) {
      openDetailModal(initialTicker);
      onClearInitialTicker?.();
    }
  }, [initialTicker]);

  // Live 30s silent streaming countdown (ON by default)
  useEffect(() => {
    if (!liveAutoRefresh) return undefined;
    setCountdownSec(30);
    const id = setInterval(() => {
      setCountdownSec((prev) => {
        if (prev <= 1) {
          if (activeTicker) {
            loadSingleFootprint(activeTicker, timeframe, tickMult, imbRatio, false);
          } else {
            fetchScreener(false, true);
          }
          return 30;
        }
        return prev - 1;
      });
    }, 1000);
    return () => clearInterval(id);
  }, [liveAutoRefresh, activeTicker, timeframe, tickMult, imbRatio]);

  const filteredStocks = useMemo(() => {
    const q = searchQuery.trim().toUpperCase();
    const list = stocks.filter((s) => {
      if (q && !s.ticker.toUpperCase().includes(q)) return false;
      if (biasFilter !== 'ALL' && s.bias !== biasFilter) return false;
      if (scanFilter === 'A_PLUS_CONFLUENCE') {
        const g = s.amt_confluence?.confluence_grade;
        return g === 'A+' || g === 'A';
      }
      if (scanFilter === 'UNFINISHED_AUCTION') {
        const ks = s.signal_keys || [];
        return ks.includes('UNFINISHED_AUCTION_HIGH') || ks.includes('UNFINISHED_AUCTION_LOW');
      }
      if (scanFilter !== 'ALL') {
        return (s.signal_keys || []).includes(scanFilter) || s.primary_scan_key === scanFilter;
      }
      return true;
    });

    return [...list].sort((a, b) => {
      if (sortBy === 'net_delta_pct') return Math.abs(b.net_delta_pct || 0) - Math.abs(a.net_delta_pct || 0);
      if (sortBy === 'stacked') return (b.stacked_buy_count + b.stacked_sell_count) - (a.stacked_buy_count + a.stacked_sell_count);
      if (sortBy === 'confluence') return (b.amt_confluence?.confluence_score || 0) - (a.amt_confluence?.confluence_score || 0);
      if (sortBy === 'rr') return (b.trade_plan?.risk_reward_ratio || 0) - (a.trade_plan?.risk_reward_ratio || 0);
      return (b.of_score || 0) - (a.of_score || 0);
    });
  }, [stocks, scanFilter, biasFilter, searchQuery, sortBy]);

  const fp = detailData?.footprint;
  const dSum = detailData?.summary;

  return (
    <div className="fp-container">
      {/* 1. HEADER & ORDER-FLOW POSTURE */}
      <div className="fp-header-row">
        <div>
          <h1 className="fp-title">👣 Footprint Order-Flow & Cluster Engine</h1>
          <p className="fp-subtitle">
            ATR-binned Bid × Ask order-flow clusters • Stacked Imbalances, Passive Absorption, Delta Divergences & Trapped Traders
          </p>
        </div>
        <div style={{ display: 'flex', alignItems: 'center', gap: '0.55rem', flexWrap: 'wrap' }}>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              if (lookupInput.trim()) openDetailModal(lookupInput);
            }}
            style={{ display: 'flex', gap: '0.35rem' }}
          >
            <input
              type="text"
              placeholder="Inspect any ticker (e.g. NVDA)"
              value={lookupInput}
              onChange={(e) => setLookupInput(e.target.value)}
              className="fp-select"
              style={{ width: '205px' }}
            />
            <button type="submit" className="fp-pill active">
              <Search size={13} /> Inspect
            </button>
          </form>
          <button
            type="button"
            className={`fp-pill ${liveAutoRefresh ? 'live-on' : ''}`}
            onClick={() => setLiveAutoRefresh((v) => !v)}
            title="Live 30s auto-streaming from Footprint Daemon"
          >
            {liveAutoRefresh && <span className="fp-live-dot" />}
            <Radio size={13} />
            {liveAutoRefresh
              ? `LIVE · ${countdownSec}s${liveMode?.session ? ` (${liveMode.session})` : ''}`
              : 'LIVE PAUSED'}
          </button>
          <button
            type="button"
            className="fp-pill"
            onClick={() => fetchScreener(true, false)}
            disabled={refreshing}
          >
            <RefreshCw size={13} className={refreshing ? 'spin' : ''} /> {refreshing ? 'Scanning...' : 'Scan Now'}
          </button>
          <button
            type="button"
            className={`fp-pill ${showInfoGuide ? 'active' : ''}`}
            onClick={() => setShowInfoGuide((v) => !v)}
            title="Open Footprint Order-Flow & On-Chart Signals Info Guide"
          >
            <Info size={13} /> Info Guide
          </button>
          {lastUpdated && (
            <span style={{ fontSize: '0.7rem', color: '#64748b', fontFamily: 'monospace' }}>
              Updated: {lastUpdated}
            </span>
          )}
        </div>
      </div>

      {showInfoGuide && (
        <TerminalInfoGuide
          title="Footprint Order-Flow &amp; On-Chart Signals Guide"
          accentColor="#34d399"
          tabs={FOOTPRINT_GUIDE_TABS}
          onClose={() => setShowInfoGuide(false)}
        />
      )}

      {posture && (
        <div className="fp-posture-grid">
          <div className="fp-kpi-card">
            <span className="fp-kpi-label">Order-Flow Regime</span>
            <span className="fp-kpi-value" style={{ color: posture.pct_pos_cvd >= 52 ? '#10b981' : '#f43f5e', fontSize: '0.94rem' }}>
              {posture.regime_label}
            </span>
            <span className="fp-kpi-sub">{stocks.length} Liquid Equities</span>
          </div>
          <div className="fp-kpi-card">
            <span className="fp-kpi-label">Positive CVD Breadth</span>
            <span className="fp-kpi-value" style={{ color: '#38bdf8' }}>{posture.pct_pos_cvd}%</span>
            <span className="fp-kpi-sub">{posture.pos_cvd_count} / {stocks.length} Net Buying</span>
          </div>
          <div className="fp-kpi-card">
            <span className="fp-kpi-label">Stacked Imbalances</span>
            <span className="fp-kpi-value" style={{ color: '#34d399' }}>
              {posture.stacked_buy_tickers} Buy / <span style={{ color: '#fb7185' }}>{posture.stacked_sell_tickers} Sell</span>
            </span>
            <span className="fp-kpi-sub">3+ Diagonal Print Zones</span>
          </div>
          <div className="fp-kpi-card">
            <span className="fp-kpi-label">Passive Absorption</span>
            <span className="fp-kpi-value" style={{ color: '#fbbf24' }}>{posture.absorption_tickers}</span>
            <span className="fp-kpi-sub">High Vol + Counter-Delta</span>
          </div>
          <div className="fp-kpi-card">
            <span className="fp-kpi-label">🧊 Iceberg Walls</span>
            <span className="fp-kpi-value" style={{ color: '#22d3ee' }}>
              {posture.iceberg_tickers ?? 0}
            </span>
            <span className="fp-kpi-sub">
              {posture.iceberg_bid_tickers ?? 0} Bid / {posture.iceberg_ask_tickers ?? 0} Ask Reloads
            </span>
          </div>
          <div className="fp-kpi-card">
            <span className="fp-kpi-label">Trapped Traders</span>
            <span className="fp-kpi-value" style={{ color: '#c084fc' }}>{posture.trapped_tickers}</span>
            <span className="fp-kpi-sub">POC Reclaim Reversals</span>
          </div>
          <div className="fp-kpi-card">
            <span className="fp-kpi-label">A+ AMT Confluence</span>
            <span className="fp-kpi-value" style={{ color: '#fbbf24' }}>{posture.a_plus_confluence_count ?? 0}</span>
            <span className="fp-kpi-sub">Order Flow × Value Area × GEX</span>
          </div>
        </div>
      )}

      {/* LIVE ORDER-FLOW ALERT TAPE */}
      {liveMode?.tape?.length > 0 && (
        <div className="fp-live-tape">
          <span
            style={{
              flex: '0 0 auto',
              fontSize: '0.67rem',
              fontWeight: 900,
              fontFamily: 'monospace',
              color: '#34d399',
              display: 'inline-flex',
              alignItems: 'center',
              gap: '5px',
              paddingRight: '0.35rem',
              borderRight: '1px solid rgba(148,163,184,0.2)',
            }}
          >
            <span className="fp-live-dot" /> ORDER-FLOW TAPE
          </span>
          {liveMode.tape.map((ev) => {
            const bull = ev.side === 'BULLISH';
            return (
              <button
                key={ev.id}
                type="button"
                className="fp-tape-chip"
                onClick={() => openDetailModal(ev.ticker)}
                title={ev.detail || ev.label}
              >
                {ev.is_new && (
                  <span style={{ background: '#10b981', color: '#04120c', fontWeight: 900, padding: '0 4px', borderRadius: '3px', fontSize: '0.58rem' }}>
                    NEW
                  </span>
                )}
                <strong style={{ color: '#f8fafc' }}>{ev.ticker}</strong>
                <span style={{ color: bull ? '#34d399' : '#fda4af' }}>${Number(ev.price || 0).toFixed(2)}</span>
                <span style={{ color: '#94a3b8' }}>{ev.label}</span>
                {ev.confluence_grade === 'A+' && (
                  <span style={{ color: '#fbbf24', fontWeight: 900 }}>🔥A+</span>
                )}
                <span style={{ color: '#64748b', fontSize: '0.6rem' }}>{ev.time}</span>
              </button>
            );
          })}
        </div>
      )}

      {/* 2. FILTER TOOLBAR */}
      <div className="fp-toolbar">
        <div className="fp-filter-row">
          {FOOTPRINT_SCANS.map((sc) => (
            <button
              key={sc.id}
              type="button"
              className={`fp-pill ${scanFilter === sc.id ? 'active' : ''}`}
              onClick={() => setScanFilter(sc.id)}
            >
              {sc.label}
            </button>
          ))}
        </div>

        <div className="fp-controls-row">
          <div className="fp-filter-row">
            {[
              { id: 'ALL', label: 'All Bias' },
              { id: 'BULLISH', label: 'Bullish Flow' },
              { id: 'BEARISH', label: 'Bearish Flow' },
              { id: 'NEUTRAL', label: 'Rotational' },
            ].map((b) => (
              <button
                key={b.id}
                type="button"
                className={`fp-pill ${biasFilter === b.id ? 'active' : ''}`}
                onClick={() => setBiasFilter(b.id)}
              >
                {b.label}
              </button>
            ))}
          </div>

          <div style={{ display: 'flex', alignItems: 'center', gap: '0.55rem', flexWrap: 'wrap' }}>
            <input
              type="text"
              placeholder="Filter ticker..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              className="fp-select"
              style={{ width: '125px' }}
            />
            <select className="fp-select" value={sortBy} onChange={(e) => setSortBy(e.target.value)}>
              <option value="of_score">Sort: OF Score</option>
              <option value="confluence">Sort: AMT+GEX Confluence</option>
              <option value="net_delta_pct">Sort: Net Delta %</option>
              <option value="stacked">Sort: Stacked Zones</option>
              <option value="rr">Sort: Risk/Reward</option>
            </select>
            <span style={{ fontSize: '0.76rem', color: '#94a3b8', fontFamily: 'monospace' }}>
              Showing <strong style={{ color: '#38bdf8' }}>{filteredStocks.length}</strong> setups
            </span>
          </div>
        </div>
      </div>

      {/* 3. SCREENER CARDS */}
      {loading ? (
        <div style={{ padding: '3rem', textAlign: 'center', color: '#94a3b8', fontFamily: 'monospace' }}>
          Scanning liquid equities on ATR-binned 15m Order Flow & Bid × Ask Imbalances...
        </div>
      ) : (
        <div className="fp-cards-grid">
          {filteredStocks.map((s) => {
            const isBear = s.bias === 'BEARISH';
            const scColor = s.of_score >= 76 ? '#10b981' : s.of_score >= 60 ? '#38bdf8' : s.of_score >= 48 ? '#fbbf24' : '#f43f5e';
            const tp = s.trade_plan || {};
            const conf = s.amt_confluence;
            const confSty = confluenceBadgeStyle(conf?.confluence_grade);
            const lbt = s.live_bar_telemetry;
            const flashCls = flashMap[s.ticker] === 'up' ? 'fp-card-flash-up' : flashMap[s.ticker] === 'dn' ? 'fp-card-flash-dn' : '';
            return (
              <div key={s.ticker} className={`fp-card ${isBear ? 'fp-card-bear' : ''} ${flashCls}`}>
                <div className="fp-card-header">
                  <div>
                    <div style={{ display: 'flex', alignItems: 'center', gap: '0.45rem', flexWrap: 'wrap' }}>
                      <span className="fp-ticker">{s.ticker}</span>
                      <span style={{ color: s.pct_change >= 0 ? '#10b981' : '#ef4444', fontFamily: 'monospace', fontWeight: 700, fontSize: '0.84rem' }}>
                        ${Number(s.price).toFixed(2)} ({s.pct_change >= 0 ? '+' : ''}{s.pct_change}%)
                      </span>
                      {s.is_live_price && (
                        <span className="fp-tag" style={{ color: '#34d399', borderColor: 'rgba(16,185,129,0.5)', display: 'inline-flex', alignItems: 'center', gap: '3px' }}>
                          <span className="fp-live-dot" style={{ width: 5, height: 5 }} /> LIVE
                        </span>
                      )}
                    </div>
                    <div style={{ fontSize: '0.67rem', color: '#64748b', fontFamily: 'monospace', marginTop: '2px' }}>
                      {s.bin_basis} · Bin ${Number(s.bin_size).toFixed(2)}
                    </div>
                  </div>
                  <div style={{ display: 'flex', alignItems: 'center', gap: '0.35rem' }}>
                    {conf?.confluence_grade && (
                      <span
                        className="fp-score-badge"
                        title={conf.confluence_headline}
                        style={{ background: confSty.bg, border: `1px solid ${confSty.border}`, color: confSty.color }}
                      >
                        {conf.confluence_grade === 'A+' ? '🔥A+' : conf.confluence_grade}
                      </span>
                    )}
                    <span className="fp-score-badge" style={{ background: `${scColor}1f`, border: `1px solid ${scColor}66`, color: scColor }}>
                      OF {s.of_score}
                    </span>
                  </div>
                </div>

                <div className="fp-tag-row">
                  <span
                    className="fp-tag"
                    style={{
                      color: isBear ? '#fda4af' : '#6ee7b7',
                      borderColor: isBear ? 'rgba(244,63,94,0.45)' : 'rgba(16,185,129,0.45)',
                    }}
                  >
                    {s.primary_scan_label}
                  </span>
                  {(s.stacked_buy_count > 0 || s.stacked_sell_count > 0) && (
                    <span className="fp-tag" style={{ color: '#fbbf24' }}>
                      Stacked {s.stacked_buy_count}B / {s.stacked_sell_count}S
                    </span>
                  )}
                  {s.iceberg_top && (
                    <span
                      className="fp-tag"
                      style={{
                        color: s.iceberg_top.side === 'BID_ICEBERG' ? '#22d3ee' : '#fb7185',
                        borderColor: s.iceberg_top.side === 'BID_ICEBERG' ? 'rgba(6,182,212,0.5)' : 'rgba(244,63,94,0.5)',
                      }}
                      title={`${s.iceberg_top.side_label} @ $${s.iceberg_top.price} (${s.iceberg_top.defended}/${s.iceberg_top.touches} defended)`}
                    >
                      🧊 {s.iceberg_top.side === 'BID_ICEBERG' ? 'BID ICE' : 'ASK ICE'} ${Number(s.iceberg_top.price).toFixed(2)}
                    </span>
                  )}
                  {(s.signals || []).slice(1, 3).map((sg, i) => (
                    <span key={i} className="fp-tag" style={{ color: sg.side === 'BULLISH' ? '#7dd3fc' : '#fda4af' }}>
                      {sg.label}
                    </span>
                  ))}
                </div>

                {lbt && (
                  <div style={{ display: 'flex', flexDirection: 'column', gap: '3px' }}>
                    <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.63rem', fontFamily: 'monospace', color: '#94a3b8' }}>
                      <span>Buy {lbt.buy_pressure_pct}% / Sell {(100 - lbt.buy_pressure_pct).toFixed(1)}%</span>
                      <span>Bar RVol {lbt.last_bar_rvol}x · {lbt.auction_control?.replace(/_/g, ' ')}</span>
                    </div>
                    <div className="fp-bp-bar">
                      <div className="fp-bp-fill" style={{ width: `${Math.min(100, Math.max(5, lbt.buy_pressure_pct))}%` }} />
                    </div>
                  </div>
                )}

                <CvdMiniSparkline series={s.cvd_series} />

                <div className="fp-tele-grid">
                  <div className="fp-tele-cell">
                    <div className="fp-tele-lbl">Net Delta</div>
                    <div className="fp-tele-val" style={{ color: s.net_delta >= 0 ? '#34d399' : '#fb7185' }}>
                      {s.net_delta >= 0 ? '+' : ''}{fmtVol(s.net_delta)} ({s.net_delta_pct >= 0 ? '+' : ''}{s.net_delta_pct}%)
                    </div>
                  </div>
                  <div className="fp-tele-cell">
                    <div className="fp-tele-lbl">CVD Final / Slope</div>
                    <div className="fp-tele-val" style={{ color: s.cvd_slope === 'UP' ? '#34d399' : s.cvd_slope === 'DOWN' ? '#fb7185' : '#cbd5e1' }}>
                      {fmtVol(s.cvd_final)} ({s.cvd_slope})
                    </div>
                  </div>
                  <div className="fp-tele-cell">
                    <div className="fp-tele-lbl">Sess VPOC / VWAP</div>
                    <div className="fp-tele-val" style={{ color: '#fbbf24' }}>
                      ${s.session_vpoc} / ${s.session_vwap ?? '-'}
                    </div>
                  </div>
                </div>

                <div className="fp-trade-strip">
                  <span style={{ color: '#94a3b8' }}>Entry <strong style={{ color: '#e2e8f0' }}>{tp.entry_zone}</strong></span>
                  <span style={{ color: '#fb7185' }}>Stop ${tp.stop}</span>
                  <span style={{ color: '#34d399' }}>T1 ${tp.target_1} ({tp.risk_reward_ratio}R)</span>
                </div>

                <div className="fp-card-actions">
                  <button type="button" className="fp-btn-primary" onClick={() => openDetailModal(s.ticker)}>
                    <Activity size={14} /> Inspect Footprint
                  </button>
                  {onInspectMarketProfile && (
                    <button
                      type="button"
                      className="fp-btn-secondary"
                      onClick={() => onInspectMarketProfile(s.ticker)}
                      title="Open 30m TPO & Volume Profile AMT Workbench"
                    >
                      <Layers size={14} /> Profile
                    </button>
                  )}
                  {onInspectDeepChart && (
                    <button type="button" className="fp-btn-secondary" onClick={() => onInspectDeepChart(s.ticker, {})}>
                      <BarChart2 size={14} /> Chart
                    </button>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      )}

      {/* 4. INTERACTIVE FOOTPRINT WORKBENCH MODAL */}
      {activeTicker && createPortal(
        <div className={`fp-modal-overlay ${isFullChart ? 'fp-overlay-fullchart' : ''}`} onClick={closeModal}>
          <div className={`fp-modal ${isFullChart ? 'fp-modal-fullchart' : ''}`} onClick={(e) => e.stopPropagation()}>
            <div className="fp-modal-header">
              <div>
                <div style={{ display: 'flex', alignItems: 'center', gap: '0.55rem', flexWrap: 'wrap' }}>
                  <h2 style={{ margin: 0, fontSize: '1.25rem', fontFamily: 'monospace', color: '#34d399' }}>
                    {activeTicker} — ATR Footprint Order-Flow Workbench
                  </h2>
                  {dSum && (
                    <span className="fp-tag" style={{ color: '#7dd3fc', borderColor: 'rgba(56,189,248,0.45)' }}>
                      {dSum.primary_scan_label} • OF Score {dSum.of_score}/100
                    </span>
                  )}
                  {fp && (
                    <span className="fp-tag" style={{ color: '#fbbf24' }}>
                      📏 Bin ${Number(fp.bin_size).toFixed(2)} ({fp.bin_basis})
                    </span>
                  )}
                </div>
                {dSum && (
                  <div style={{ fontSize: '0.74rem', color: '#94a3b8', marginTop: '3px', fontFamily: 'monospace' }}>
                    Price ${dSum.price} ({dSum.pct_change >= 0 ? '+' : ''}{dSum.pct_change}%) • Source: {fp?.data_source} • Session Δ: {dSum.net_delta >= 0 ? '+' : ''}{fmtVol(dSum.net_delta)} ({dSum.net_delta_pct >= 0 ? '+' : ''}{dSum.net_delta_pct}%)
                  </div>
                )}
              </div>

              <div style={{ display: 'flex', alignItems: 'center', gap: '0.4rem', flexWrap: 'wrap' }}>
                <button
                  type="button"
                  className={`fp-pill ${liveAutoRefresh ? 'live-on' : ''}`}
                  onClick={() => setLiveAutoRefresh((v) => !v)}
                  title="Auto-stream live cluster bar every 30s"
                  style={{ fontSize: '0.67rem' }}
                >
                  {liveAutoRefresh && <span className="fp-live-dot" />}
                  <Radio size={12} />
                  {liveAutoRefresh ? `LIVE ${countdownSec}s` : 'LIVE PAUSED'}
                </button>
                {onInspectMarketProfile && (
                  <button
                    type="button"
                    className="fp-pill"
                    onClick={() => {
                      const sym = activeTicker;
                      closeModal();
                      onInspectMarketProfile(sym);
                    }}
                    style={{ fontSize: '0.67rem', color: '#7dd3fc' }}
                    title="Inspect 30m TPO & Volume Profile AMT Workbench"
                  >
                    <Layers size={12} /> Market Profile
                  </button>
                )}
                {onInspectDeepChart && (
                  <button
                    type="button"
                    className="fp-pill"
                    onClick={() => {
                      const sym = activeTicker;
                      closeModal();
                      onInspectDeepChart(sym, {});
                    }}
                    style={{ fontSize: '0.67rem' }}
                  >
                    <BarChart2 size={12} /> Deep Chart
                  </button>
                )}
                {['5m', '15m', '30m', '1H'].map((tf) => (
                  <button
                    key={tf}
                    type="button"
                    className={`fp-pill ${timeframe === tf ? 'active' : ''}`}
                    onClick={() => {
                      setTimeframe(tf);
                      setSignalCallout(null);
                      loadSingleFootprint(activeTicker, tf, tickMult, imbRatio, true);
                    }}
                  >
                    {tf}
                  </button>
                ))}
                {[
                  { mult: 0.5, label: 'Fine 0.5x' },
                  { mult: 1.0, label: 'Auto ATR' },
                  { mult: 2.0, label: 'Coarse 2x' },
                ].map((opt) => (
                  <button
                    key={opt.mult}
                    type="button"
                    className={`fp-pill ${Math.abs(tickMult - opt.mult) < 0.05 ? 'active' : ''}`}
                    onClick={() => {
                      setTickMult(opt.mult);
                      loadSingleFootprint(activeTicker, timeframe, opt.mult, imbRatio, true);
                    }}
                    style={{ fontSize: '0.67rem' }}
                  >
                    {opt.label}
                  </button>
                ))}
                {[2.5, 3.0, 4.0].map((ir) => (
                  <button
                    key={ir}
                    type="button"
                    className={`fp-pill ${Math.abs(imbRatio - ir) < 0.05 ? 'active' : ''}`}
                    onClick={() => {
                      setImbRatio(ir);
                      loadSingleFootprint(activeTicker, timeframe, tickMult, ir, true);
                    }}
                    style={{ fontSize: '0.67rem' }}
                    title="Diagonal Bid/Ask Imbalance Ratio"
                  >
                    {ir}x Imb
                  </button>
                ))}
                <button
                  type="button"
                  className={`fp-pill ${isFullChart ? 'active' : ''}`}
                  onClick={() => setIsFullChart((v) => !v)}
                  title="Toggle Full Chart View (Esc to exit)"
                >
                  {isFullChart ? <><Minimize2 size={12} /> Exit Full Chart</> : <><Maximize2 size={12} /> Full Chart</>}
                </button>
                <button
                  type="button"
                  onClick={closeModal}
                  style={{ background: 'transparent', border: '1px solid rgba(148,163,184,0.3)', color: '#cbd5e1', borderRadius: '6px', padding: '0.32rem', cursor: 'pointer' }}
                >
                  <X size={17} />
                </button>
              </div>
            </div>

            {detailLoading ? (
              <div style={{ padding: '3rem', textAlign: 'center', color: '#94a3b8', fontFamily: 'monospace' }}>
                Building true 1m Bid × Ask order-flow clusters and ATR-binned Footprint chart for {activeTicker}...
              </div>
            ) : !fp ? (
              <div style={{ padding: '2rem', color: '#f87171', fontFamily: 'monospace' }}>
                {detailData?.error || 'Footprint data unavailable right now.'}
              </div>
            ) : (
              <div className={`fp-workbench-body ${isFullChart ? 'fp-workbench-fullchart' : ''}`}>
                <div className="fp-panel">
                  {signalCallout && (
                    <div className="fp-callout-box">
                      <div>
                        <strong style={{ color: signalCallout.side === 'BULLISH' ? '#34d399' : '#fda4af' }}>
                          {signalCallout.label} · {signalCallout.time_label} @ ${Number(signalCallout.price).toFixed(2)}
                        </strong>
                        <div style={{ color: '#e2e8f0', marginTop: '2px' }}>{signalCallout.detail}</div>
                      </div>
                      <button
                        type="button"
                        onClick={() => setSignalCallout(null)}
                        style={{ background: 'transparent', border: 'none', color: '#94a3b8', cursor: 'pointer', fontWeight: 800 }}
                      >
                        ✕
                      </button>
                    </div>
                  )}

                  {/* Order-Flow Combat Verdict (Hidden Absorber vs Aggressive Lifter/Hitter) & Session Wall Movement */}
                  {(fp.orderflow_combat || fp.wall_movement) && (
                    <div className="fp-combat-wall-strip" data-testid="fp-combat-wall-strip">
                      {fp.orderflow_combat && (() => {
                        const cb = fp.orderflow_combat;
                        const cCol = cb.bias === 'BULLISH' ? '#34d399' : (cb.bias === 'BEARISH' ? '#fb7185' : '#fbbf24');
                        return (
                          <div className="fp-combat-card" data-testid="fp-orderflow-combat-card" style={{ borderColor: `${cCol}55` }}>
                            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 6, flexWrap: 'wrap' }}>
                              <span style={{ fontSize: '0.7rem', fontWeight: 900, color: cCol }}>{cb.badge}</span>
                              <span style={{ fontSize: '0.58rem', padding: '1px 5px', borderRadius: 4, background: `${cCol}22`, color: cCol, fontWeight: 900 }}>
                                {cb.bias} · {cb.recent_delta_pct >= 0 ? '+' : ''}{cb.recent_delta_pct}% Δ
                              </span>
                            </div>
                            <div style={{ fontSize: '0.62rem', color: '#cbd5e1', lineHeight: 1.32 }}>{cb.explanation}</div>
                            {cb.wall_combat_note && (
                              <div style={{ fontSize: '0.61rem', color: '#fde68a', fontWeight: 800 }}>⚡ {cb.wall_combat_note}</div>
                            )}
                            <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap', fontSize: '0.58rem', color: '#94a3b8' }}>
                              <span>Lift <strong style={{ color: '#34d399' }}>{cb.aggr_lift_score}</strong></span>
                              <span>Hit <strong style={{ color: '#fb7185' }}>{cb.aggr_hit_score}</strong></span>
                              <span>Hid Bid <strong style={{ color: '#22d3ee' }}>{cb.hidden_bid_absorb_score}</strong></span>
                              <span>Hid Ask <strong style={{ color: '#fb923c' }}>{cb.hidden_ask_absorb_score}</strong></span>
                            </div>
                          </div>
                        );
                      })()}

                      {fp.wall_movement && (() => {
                        const wm = fp.wall_movement;
                        const wCol = wm.direction === 'BULLISH' ? '#34d399' : (wm.direction === 'BEARISH' ? '#fb7185' : '#fbbf24');
                        return (
                          <div className="fp-wallmove-card" data-testid="fp-wall-movement-card" style={{ borderColor: `${wCol}55` }}>
                            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 6, flexWrap: 'wrap' }}>
                              <span style={{ fontSize: '0.7rem', fontWeight: 900, color: wCol }}>{wm.label}</span>
                              <span style={{ fontSize: '0.58rem', color: wm.net_gex_now_m < 0 ? '#fda4af' : '#7dd3fc', fontWeight: 800 }}>
                                {wm.gex_regime === 'NEGATIVE_GAMMA' ? '-GEX' : '+GEX'} {wm.net_gex_now_m != null ? `${wm.net_gex_now_m >= 0 ? '+' : ''}${wm.net_gex_now_m}M` : ''}
                                {wm.call_vol_pct != null ? ` · ${wm.call_vol_pct}% Calls` : ''}
                              </span>
                            </div>
                            <div style={{ display: 'flex', flexWrap: 'wrap', gap: '5px', fontSize: '0.61rem' }}>
                              {wm.call_wall_now && (
                                <span style={{ color: '#fb923c', fontWeight: 800 }}>
                                  CW ${wm.call_wall_now}{wm.intraday_call_wall && wm.intraday_call_wall !== wm.call_wall_now ? ` → Live $${wm.intraday_call_wall}` : ''}
                                </span>
                              )}
                              {wm.put_wall_now && (
                                <span style={{ color: '#34d399', fontWeight: 800 }}>
                                  · PW ${wm.put_wall_now}{wm.intraday_put_wall && wm.intraday_put_wall !== wm.put_wall_now ? ` → Live $${wm.intraday_put_wall}` : ''}
                                </span>
                              )}
                              {wm.zero_gamma && (
                                <span style={{ color: '#c084fc', fontWeight: 800 }}>
                                  · Zγ ${wm.zero_gamma} ({wm.above_zero_gamma ? 'Above' : 'Below'})
                                </span>
                              )}
                              {wm.max_pain && (
                                <span style={{ color: '#cbd5e1', fontWeight: 700 }}>· MP ${wm.max_pain}</span>
                              )}
                            </div>
                            <div style={{ fontSize: '0.6rem', color: '#94a3b8' }}>
                              {(wm.drivers || []).join(' · ')}
                            </div>
                          </div>
                        );
                      })()}
                    </div>
                  )}

                  <FootprintClusterGrid
                    fp={fp}
                    isFullChart={isFullChart}
                    onInspectSignal={(sig) => setSignalCallout((prev) => (prev?.key === sig.key && prev?.time_label === sig.time_label ? null : sig))}
                    focusedCandleIdx={signalCallout?.candle_idx ?? null}
                  />
                </div>

                {!isFullChart && (
                  <div style={{ display: 'flex', flexDirection: 'column', gap: '0.85rem' }}>
                    {dSum?.trade_plan && (
                      <div className="fp-panel">
                        <div style={{ fontSize: '0.76rem', fontWeight: 900, color: '#38bdf8', fontFamily: 'monospace' }}>
                          🎯 ORDER-FLOW TRADE PLAN ({dSum.bias})
                        </div>
                        <p style={{ fontSize: '0.75rem', color: '#cbd5e1', margin: 0, lineHeight: 1.4 }}>{dSum.trade_plan.thesis}</p>
                        <div className="fp-tele-grid" style={{ gridTemplateColumns: '1fr 1fr' }}>
                          <div className="fp-tele-cell">
                            <div className="fp-tele-lbl">Entry Zone</div>
                            <div className="fp-tele-val">{dSum.trade_plan.entry_zone}</div>
                          </div>
                          <div className="fp-tele-cell">
                            <div className="fp-tele-lbl">Invalidation Stop</div>
                            <div className="fp-tele-val" style={{ color: '#fb7185' }}>${dSum.trade_plan.stop}</div>
                          </div>
                          <div className="fp-tele-cell">
                            <div className="fp-tele-lbl">Target 1 (R:R)</div>
                            <div className="fp-tele-val" style={{ color: '#34d399' }}>
                              ${dSum.trade_plan.target_1} ({dSum.trade_plan.risk_reward_ratio}R)
                            </div>
                          </div>
                          <div className="fp-tele-cell">
                            <div className="fp-tele-lbl">Target 2</div>
                            <div className="fp-tele-val" style={{ color: '#6ee7b7' }}>${dSum.trade_plan.target_2}</div>
                          </div>
                        </div>
                      </div>
                    )}

                    {fp.live_bar_telemetry && (
                      <div className="fp-panel">
                        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                          <span style={{ fontSize: '0.76rem', fontWeight: 900, color: '#34d399', fontFamily: 'monospace' }}>
                            ⚡ LIVE TAPE &amp; FORMING BAR
                          </span>
                          <span style={{ fontSize: '0.66rem', fontFamily: 'monospace', color: fp.live_bar_telemetry.is_forming_bar ? '#34d399' : '#94a3b8' }}>
                            {fp.live_bar_telemetry.is_forming_bar
                              ? `${fp.live_bar_telemetry.elapsed_min}/${fp.live_bar_telemetry.tf_min}m · ${fp.live_bar_telemetry.remaining_min}m left`
                              : 'Session Complete'}
                          </span>
                        </div>
                        <div className="fp-bp-bar" style={{ height: '6px' }}>
                          <div className="fp-bp-fill" style={{ width: `${fp.live_bar_telemetry.buy_pressure_pct}%` }} />
                        </div>
                        <div className="fp-tele-grid" style={{ gridTemplateColumns: '1fr 1fr' }}>
                          <div className="fp-tele-cell">
                            <div className="fp-tele-lbl">Δ Velocity / Accel</div>
                            <div className="fp-tele-val" style={{ color: fp.live_bar_telemetry.delta_per_min >= 0 ? '#34d399' : '#fb7185' }}>
                              {fp.live_bar_telemetry.delta_per_min >= 0 ? '+' : ''}{fmtVol(fp.live_bar_telemetry.delta_per_min)}/m · {fp.live_bar_telemetry.delta_accel?.replace(/_/g, ' ')}
                            </div>
                          </div>
                          <div className="fp-tele-cell">
                            <div className="fp-tele-lbl">Bar RVol / Control</div>
                            <div className="fp-tele-val">
                              {fp.live_bar_telemetry.last_bar_rvol}x · {fp.live_bar_telemetry.auction_control?.replace(/_/g, ' ')}
                            </div>
                          </div>
                        </div>
                      </div>
                    )}

                    {fp.iceberg_detector && (() => {
                      const ice = fp.iceberg_detector;
                      const isBidDom = ice.dominant_side === 'BID_ICEBERG';
                      const hasIce = (ice.icebergs || []).length > 0;
                      const stCol = ice.status === 'ACTIVE_BID_ICEBERG' ? '#22d3ee'
                        : (ice.status === 'ACTIVE_ASK_ICEBERG' ? '#fb7185'
                        : (ice.status === 'TWO_WAY_ICEBERGS' ? '#c084fc' : '#94a3b8'));
                      return (
                        <div className="fp-panel" data-testid="fp-iceberg-xray-panel" style={{ borderColor: hasIce ? `${stCol}55` : undefined }}>
                          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '6px', flexWrap: 'wrap' }}>
                            <span style={{ fontSize: '0.76rem', fontWeight: 900, color: '#22d3ee', fontFamily: 'monospace' }}>
                              🧊 LIVE TICK-TAPE ICEBERG X-RAY
                            </span>
                            <div style={{ display: 'flex', alignItems: 'center', gap: '5px' }}>
                              <span style={{ fontSize: '0.62rem', fontFamily: 'monospace', color: stCol, fontWeight: 800, padding: '1px 6px', borderRadius: '4px', border: `1px solid ${stCol}55`, background: `${stCol}1a` }}>
                                {String(ice.status || 'NONE').replace(/_/g, ' ')}
                              </span>
                              <button
                                type="button"
                                onClick={refreshIcebergsOnly}
                                disabled={icebergRefreshing}
                                className="fp-zoom-btn"
                                title="Re-scan live Tradier tick tape (last 15m)"
                              >
                                <RefreshCw size={10} className={icebergRefreshing ? 'animate-spin' : ''} />
                              </button>
                            </div>
                          </div>

                          <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.64rem', fontFamily: 'monospace', color: '#94a3b8' }}>
                            <span>
                              {(ice.tick_count_analyzed || 0).toLocaleString()} ticks ({ice.window_mins}m)
                              {ice.data_source && (
                                <span style={{ color: ice.data_source === 'TRADIER_TICK_LIVE' ? '#34d399' : '#7dd3fc', marginLeft: 5, fontWeight: 800 }}>
                                  · {ice.data_source === 'TRADIER_TICK_LIVE' ? 'LIVE RTH' : 'RTH CLOSE'}
                                </span>
                              )}
                            </span>
                            <span>NBBO {fmtVol(ice.displayed_bid_shares)}×{fmtVol(ice.displayed_ask_shares)} · ${ice.total_hidden_notional_m}M hidden</span>
                          </div>

                          {hasIce ? (
                            <div style={{ display: 'flex', flexDirection: 'column', gap: '5px' }}>
                              {(ice.icebergs || []).slice(0, 4).map((w, wi) => {
                                const isBidW = w.side === 'BID_ICEBERG';
                                const wCol = isBidW ? '#22d3ee' : '#fb7185';
                                const liveSpot = Number(fp.spot_price || 0);
                                const wPad = Math.max(0.05, Number(fp.bin_size || 0.25) * 0.5);
                                const wStatusRaw = String(w.status || '').toUpperCase();
                                const isBrokenW =
                                  w.is_holding === false ||
                                  wStatusRaw.startsWith('BROKEN') ||
                                  (isBidW && liveSpot > 0 && Number(w.price) > liveSpot + wPad) ||
                                  (!isBidW && liveSpot > 0 && Number(w.price) < liveSpot - wPad);
                                const stDisp = isBrokenW ? (isBidW ? 'BROKEN' : 'SQUEEZED') : 'HOLDING';
                                return (
                                  <div
                                    key={`${w.price}-${wi}`}
                                    style={{
                                      padding: '6px 8px',
                                      borderRadius: '7px',
                                      background: 'rgba(2, 6, 23, 0.72)',
                                      border: `1px ${isBrokenW ? 'dashed' : 'solid'} ${wCol}55`,
                                      opacity: isBrokenW ? 0.84 : 1,
                                      fontFamily: 'monospace',
                                      fontSize: '0.66rem',
                                      display: 'flex',
                                      flexDirection: 'column',
                                      gap: '2px',
                                    }}
                                  >
                                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                                      <span style={{ fontWeight: 900, color: wCol }}>
                                        {isBidW ? '🧊 BID' : '🧱 ASK'} ${Number(w.price).toFixed(2)}{' '}
                                        <span style={{ color: isBrokenW ? '#fbbf24' : '#34d399' }}>· {stDisp}</span>
                                      </span>
                                      <span style={{ color: '#e2e8f0', fontWeight: 800 }}>
                                        {w.hidden_multiple}x shown · {w.confidence}% conf
                                      </span>
                                    </div>
                                    <div style={{ display: 'flex', justifyContent: 'space-between', color: '#94a3b8', fontSize: '0.61rem' }}>
                                      <span>
                                        {fmtVol(w.total_vol)} shs (${w.notional_m}M) · {w.reloads}x reloads
                                        {w.hold_ratio_pct != null
                                          ? ` · ${w.hold_ratio_pct}% held${w.barrier_tests ? ` (${w.barrier_holds}/${w.barrier_tests})` : ''}`
                                          : ''}
                                        {w.absorbing_pct != null ? ` · ${w.absorbing_pct}% abs` : ''}
                                      </span>
                                      {w.anchor && <span style={{ color: '#fbbf24' }}>@{w.anchor}</span>}
                                    </div>
                                  </div>
                                );
                              })}
                            </div>
                          ) : (
                            <div style={{ fontSize: '0.68rem', color: '#64748b', fontFamily: 'monospace' }}>
                              No concentrated hidden reserve reloads detected across the last {(ice.tick_count_analyzed || 0).toLocaleString()} tick prints ({isBidDom ? 'Bid' : 'Balanced'}).
                            </div>
                          )}

                          {ice.trade_plan && (
                            <div style={{ padding: '6px 8px', borderRadius: '6px', background: 'rgba(6, 182, 212, 0.08)', border: '1px solid rgba(6, 182, 212, 0.3)', fontFamily: 'monospace', fontSize: '0.64rem', color: '#e2e8f0' }}>
                              <div style={{ fontWeight: 800, color: '#22d3ee', marginBottom: '2px' }}>
                                🎯 ICEBERG PLAN ({ice.trade_plan.direction} · {ice.trade_plan.confidence}% Conf · 1:{ice.trade_plan.reward_risk}R)
                              </div>
                              <div>
                                Entry ${ice.trade_plan.entry} · Stop <span style={{ color: '#fb7185' }}>${ice.trade_plan.stop} (-{ice.trade_plan.risk_pct}%)</span> · T1 <span style={{ color: '#34d399' }}>${ice.trade_plan.target_1}</span> · T2 <span style={{ color: '#6ee7b7' }}>${ice.trade_plan.target_2}</span>
                              </div>
                            </div>
                          )}
                        </div>
                      );
                    })()}

                    {fp.amt_confluence && (
                      <div className="fp-panel">
                        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                          <span style={{ fontSize: '0.76rem', fontWeight: 900, color: '#fbbf24', fontFamily: 'monospace' }}>
                            🏛️ AMT + OPTIONS GEX CONFLUENCE
                          </span>
                          <span
                            className="fp-score-badge"
                            style={{
                              background: confluenceBadgeStyle(fp.amt_confluence.confluence_grade).bg,
                              border: `1px solid ${confluenceBadgeStyle(fp.amt_confluence.confluence_grade).border}`,
                              color: confluenceBadgeStyle(fp.amt_confluence.confluence_grade).color,
                            }}
                          >
                            {fp.amt_confluence.confluence_grade} ({fp.amt_confluence.confluence_score})
                          </span>
                        </div>
                        <p style={{ fontSize: '0.72rem', color: '#cbd5e1', margin: 0, lineHeight: 1.38 }}>
                          {fp.amt_confluence.confluence_headline}
                        </p>
                        <div className="fp-tele-grid" style={{ gridTemplateColumns: '1fr 1fr' }}>
                          <div className="fp-tele-cell">
                            <div className="fp-tele-lbl">21D VA (VAL–POC–VAH)</div>
                            <div className="fp-tele-val" style={{ fontSize: '0.68rem' }}>
                              {fp.amt_confluence.val_21d ? `$${fp.amt_confluence.val_21d} · $${fp.amt_confluence.poc_21d} · $${fp.amt_confluence.vah_21d}` : 'Open Market Profile to sync'}
                            </div>
                          </div>
                          <div className="fp-tele-cell">
                            <div className="fp-tele-lbl">GEX Walls / Zero γ / MP</div>
                            <div className="fp-tele-val" style={{ fontSize: '0.66rem' }}>
                              PW ${fp.gex_levels?.put_wall ?? fp.amt_confluence.put_wall ?? '-'} · CW ${fp.gex_levels?.call_wall ?? fp.amt_confluence.call_wall ?? '-'} · Zγ ${fp.gex_levels?.zero_gamma ?? '-'} · MP ${fp.gex_levels?.max_pain ?? fp.amt_confluence.max_pain ?? '-'}
                            </div>
                          </div>
                        </div>
                      </div>
                    )}

                    <div className="fp-panel">
                      <div style={{ fontSize: '0.76rem', fontWeight: 900, color: '#34d399', fontFamily: 'monospace' }}>
                        📈 SESSION CUMULATIVE VOLUME DELTA (CVD)
                      </div>
                      <CvdMiniSparkline series={fp.cvd_series} width={340} height={95} />
                      <div className="fp-tele-grid" style={{ gridTemplateColumns: '1fr 1fr' }}>
                        <div className="fp-tele-cell">
                          <div className="fp-tele-lbl">Session Vol / Δ%</div>
                          <div className="fp-tele-val">
                            {fmtVol(fp.session_vol)} ({fp.net_delta_pct >= 0 ? '+' : ''}{fp.net_delta_pct}%)
                          </div>
                        </div>
                        <div className="fp-tele-cell">
                          <div className="fp-tele-lbl">VPOC / VWAP</div>
                          <div className="fp-tele-val" style={{ color: '#fbbf24' }}>
                            ${fp.session_vpoc} / ${fp.session_vwap ?? '-'}
                          </div>
                        </div>
                        <div className="fp-tele-cell">
                          <div className="fp-tele-lbl">Session VAL–VAH</div>
                          <div className="fp-tele-val">${fp.session_val}–${fp.session_vah}</div>
                        </div>
                        <div className="fp-tele-cell">
                          <div className="fp-tele-lbl">Stacked Zones</div>
                          <div className="fp-tele-val">
                            <span style={{ color: '#34d399' }}>{fp.stacked_buy_count} Buy</span> / <span style={{ color: '#fb7185' }}>{fp.stacked_sell_count} Sell</span>
                          </div>
                        </div>
                      </div>
                    </div>

                    <div className="fp-panel">
                      <div style={{ fontSize: '0.76rem', fontWeight: 900, color: '#fbbf24', fontFamily: 'monospace' }}>
                        ⚡ DETECTED FOOTPRINT SCANS ({(fp.signals || []).length})
                      </div>
                      {(fp.signals || []).length === 0 ? (
                        <div style={{ fontSize: '0.72rem', color: '#64748b', fontFamily: 'monospace' }}>
                          No extreme order-flow imbalance or trapped reversal signals triggered yet.
                        </div>
                      ) : (
                        <div style={{ display: 'flex', flexDirection: 'column', gap: '0.45rem' }}>
                          {fp.signals.map((sig, i) => (
                            <button
                              key={i}
                              type="button"
                              onClick={() => setSignalCallout(sig)}
                              className="fp-tele-cell"
                              style={{
                                textAlign: 'left',
                                cursor: 'pointer',
                                borderLeft: `3px solid ${sig.side === 'BULLISH' ? '#10b981' : sig.side === 'BEARISH' ? '#f43f5e' : '#fbbf24'}`,
                              }}
                            >
                              <div className="fp-tele-val" style={{ fontSize: '0.71rem' }}>
                                {sig.label} ({sig.time_label} · ${Number(sig.price).toFixed(2)})
                              </div>
                              <div style={{ fontSize: '0.65rem', color: '#94a3b8', marginTop: '2px', lineHeight: 1.35 }}>
                                {sig.detail}
                              </div>
                            </button>
                          ))}
                        </div>
                      )}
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
