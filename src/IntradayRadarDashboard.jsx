import React, { useState, useMemo } from 'react';
import {
  Radio, Zap, Flame, TrendingUp, Activity, Target, Search,
  RefreshCw, Layers, Copy, Check, LayoutGrid, List, Sparkles,
  Crosshair, ArrowUpRight, ShieldAlert, BarChart2
} from 'lucide-react';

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
  const pmh = intradaySpark.pmh;
  const pml = intradaySpark.pml;
  const pmSplitIdx = intradaySpark.pm_split_idx ?? 6;
  const orbHigh = intradaySpark.orb_high;
  const orbLow = intradaySpark.orb_low;
  const fvgZone = intradaySpark.fvg_zone;
  const ifvgZone = intradaySpark.ifvg_zone;
  const sweepLvl = intradaySpark.sweep_level;
  const sweepSide = intradaySpark.sweep_side;

  const allVals = [...prices, ...vwap];
  if (pmh) allVals.push(pmh);
  if (pml) allVals.push(pml);
  if (orbHigh) allVals.push(orbHigh);
  if (orbLow) allVals.push(orbLow);
  if (fvgZone?.low) allVals.push(fvgZone.low, fvgZone.high);
  if (ifvgZone?.low) allVals.push(ifvgZone.low, ifvgZone.high);
  if (sweepLvl) allVals.push(sweepLvl);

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

  return (
    <div style={{ background: 'rgba(2, 6, 23, 0.68)', borderRadius: '8px', border: '1px solid rgba(51, 65, 85, 0.5)', padding: '6px 8px' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 3, fontSize: '0.6rem', color: '#94a3b8' }}>
        <span style={{ fontWeight: 800, color: '#cbd5e1', letterSpacing: '0.03em' }}>23/5 OVERNIGHT + PREMARKET + INTRADAY TAPE</span>
        <div style={{ display: 'flex', gap: 6, alignItems: 'center' }}>
          <span style={{ color: '#38bdf8', fontWeight: 700 }}>-- ONH/PMH</span>
          <span style={{ color: '#fbbf24', fontWeight: 700 }}>― VWAP</span>
          <span style={{ color: '#ec4899', fontWeight: 700 }}>-- ORB</span>
          {fvgZone && <span style={{ color: fvgZone.side === 'BULL' ? '#34d399' : '#fb7185', fontWeight: 700 }}>▭ FVG</span>}
          {ifvgZone && <span style={{ color: '#f59e0b', fontWeight: 700 }}>▭ IFVG</span>}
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

export default function IntradayRadarDashboard({
  intradayData,
  loading,
  onTickerClick,
  onOpenFundamentals,
  onRefresh
}) {
  const [activePlaybook, setActivePlaybook] = useState('ALL');
  const [searchQuery, setSearchQuery] = useState('');
  const [sortBy, setSortBy] = useState('tape_speed_score');
  const [chartMode, setChartMode] = useState('dual'); // 'intraday' | '30d' | 'dual'
  const [viewMode, setViewMode] = useState('cards'); // 'cards' | 'table'
  const [copiedTicker, setCopiedTicker] = useState(null);

  // Normalize whether intradayData is passed as full payload or results array
  const results = useMemo(() => {
    if (!intradayData) return [];
    if (Array.isArray(intradayData)) return intradayData;
    if (Array.isArray(intradayData.results)) return intradayData.results;
    return [];
  }, [intradayData]);

  const matchesPlaybook = (item, pb) => {
    if (!item) return false;
    if (pb === 'ALL') return true;
    if (pb === 'NEAR_PIVOT') return Boolean(item.is_near_pivot);
    if (pb === 'BLUE_DOT') return Boolean(item.is_blue_dot);
    if (pb === 'LIQUIDITY_SWEEP' && item.smc_patterns?.has_sweep) return true;
    if (pb === 'FVG_GAP' && item.smc_patterns?.has_fvg) return true;
    if (pb === 'IFVG_FLIP' && item.smc_patterns?.has_ifvg) return true;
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
      gamma_sweeps: results.filter((x) => matchesPlaybook(x, 'GAMMA_SWEEP')).length,
      liquidity_sweeps: results.filter((x) => matchesPlaybook(x, 'LIQUIDITY_SWEEP')).length,
      fvg_gaps: results.filter((x) => matchesPlaybook(x, 'FVG_GAP')).length,
      ifvg_flips: results.filter((x) => matchesPlaybook(x, 'IFVG_FLIP')).length,
      smc_combos: results.filter((x) => Boolean(x.smc_patterns?.is_smc_combo)).length,
      bull_flag_coils: results.filter((x) => matchesPlaybook(x, 'BULL_FLAG_COIL')).length,
      blue_dot_leaders: results.filter((x) => matchesPlaybook(x, 'BLUE_DOT')).length,
      avg_rvol: results.length
        ? (results.reduce((acc, x) => acc + (x.vol_multiplier || 1), 0) / results.length).toFixed(2)
        : (rawKpis.avg_rvol || '1.85'),
      avg_cp_ratio: results.length
        ? (results.reduce((acc, x) => acc + (x.call_put_ratio || 1), 0) / results.length).toFixed(2)
        : (rawKpis.avg_cp_ratio || '2.10')
    };
  }, [intradayData, results]);

  const flashingStocks = useMemo(() => {
    return results
      .filter((x) => Boolean(x.is_near_pivot))
      .sort((a, b) => {
        const tp = tierPriority(a.pivot_flash_tier) - tierPriority(b.pivot_flash_tier);
        if (tp !== 0) return tp;
        return Math.abs(a.nearest_pivot_dist_pct ?? 99) - Math.abs(b.nearest_pivot_dist_pct ?? 99);
      });
  }, [results]);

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

    if (activePlaybook !== 'ALL') {
      list = list.filter((x) => matchesPlaybook(x, activePlaybook));
    }

    if (searchQuery.trim()) {
      const q = searchQuery.trim().toUpperCase();
      list = list.filter(
        (x) =>
          (x.ticker || '').toUpperCase().includes(q) ||
          (x.name || '').toUpperCase().includes(q) ||
          (x.sector || '').toUpperCase().includes(q) ||
          (x.playbook_label || '').toUpperCase().includes(q) ||
          (x.pivot_flash_label || '').toUpperCase().includes(q) ||
          (x.smc_patterns?.summary || '').toUpperCase().includes(q) ||
          (x.smc_patterns?.combo_label || '').toUpperCase().includes(q) ||
          (x.confluence_engines || []).some((e) => e.toUpperCase().includes(q))
      );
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
      if (sortBy === 'tape_speed_score') return (b.tape_speed_score || 0) - (a.tape_speed_score || 0);
      if (sortBy === 'vol_multiplier') return (b.vol_multiplier || 0) - (a.vol_multiplier || 0);
      if (sortBy === 'call_put_ratio') return (b.call_put_ratio || 0) - (a.call_put_ratio || 0);
      if (sortBy === 'day_change_pct') return (b.day_change_pct || 0) - (a.day_change_pct || 0);
      if (sortBy === 'alpha_30d_pct') return (b.alpha_30d_pct || 0) - (a.alpha_30d_pct || 0);
      if (sortBy === 'vwap_slope') return (b.vwap_slope || 0) - (a.vwap_slope || 0);
      if (sortBy === 'pm_dist_pmh_pct') return (b.pm_dist_pmh_pct || 0) - (a.pm_dist_pmh_pct || 0);
      return 0;
    });

    return list;
  }, [results, activePlaybook, searchQuery, sortBy]);

  const spotlight = useMemo(() => {
    if (activePlaybook !== 'ALL' || searchQuery.trim()) {
      return filteredResults[0] || null;
    }
    if (intradayData && !Array.isArray(intradayData) && intradayData.spotlight) {
      return intradayData.spotlight;
    }
    return results[0] || null;
  }, [intradayData, results, activePlaybook, searchQuery, filteredResults]);

  const handleCopyTicket = (e, item) => {
    e.stopPropagation();
    const tp = item.trade_plan || {};
    const smcLine = item.smc_patterns?.summary ? `\n5m SMC Structure: ${item.smc_patterns.summary}` : '';
    const text = `📡 [APEX INTRADAY RADAR 3.0 TICKET] $${item.ticker} (${item.setup_grade || 'A+'} | Tape Score ${item.tape_speed_score || 90}/100)
Playbook: ${item.playbook_label || '15m ORB Breakout'}${smcLine}
23/5 Pre-Open Range (21:00-09:30 ET): ONH/PMH $${(item.pmh || item.orb_pivot)?.toFixed(2)} | ONL/PML $${(item.pml || item.orb_low || item.orb_pivot)?.toFixed(2)} (${item.pm_status || 'Active'})
Entry Trigger: $${tp.entry_trigger || item.current_price} | 15m ORB Pivot: $${item.orb_pivot?.toFixed(2)} | VWAP: $${item.vwap?.toFixed(2) || 'N/A'}
Stop Loss: $${tp.stop_loss || 'N/A'} (-${tp.risk_pct || 1.5}%) [VWAP Stop: $${tp.vwap_stop || 'N/A'}]
Scalp Target 1 (1.8R): $${tp.scalp_target_1 || 'N/A'} | Runner Target 2 (3.2R): $${tp.runner_target_2 || 'N/A'}
RVOL: ${item.vol_multiplier?.toFixed(2)}x | Call/Put: ${item.call_put_ratio?.toFixed(2)}x | HVN POC: $${item.hvn_proxy?.toFixed(2)}`;
    navigator.clipboard.writeText(text);
    setCopiedTicker(item.ticker);
    setTimeout(() => setCopiedTicker(null), 2000);
  };

  const getGradeStyle = (grade) => {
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
                style={{
                  display: 'inline-flex',
                  alignItems: 'center',
                  gap: '6px',
                  background: 'rgba(16, 185, 129, 0.16)',
                  border: '1px solid rgba(16, 185, 129, 0.48)',
                  color: '#34d399',
                  fontWeight: 800,
                  fontSize: '0.67rem',
                  padding: '3px 9px',
                  borderRadius: '6px',
                  fontFamily: 'monospace'
                }}
              >
                <span className="radar-beacon-dot" />
                ⚡ {intradayData?.sampling_interval_sec || 15}s LIVE ALPACA TAPE{lastUpdatedLabel ? ` (${lastUpdatedLabel})` : ''}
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
          </div>
        </div>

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
            { id: 'VWAP_RECLAIM', label: '⚓ VWAP RECLAIMS', value: kpis.vwap_reclaims, sub: 'Institutional AVWAP Support', color: '#fbbf24', border: 'rgba(251,191,36,0.4)' },
            { id: 'HOD_THRUST', label: '🚀 HOD / PDH THRUSTS', value: kpis.hod_thrusts, sub: 'Slicing Prev Day High', color: '#10b981', border: 'rgba(16,185,129,0.4)' },
            { id: 'GAMMA_SWEEP', label: '⚡ GAMMA CALL SWEEPS', value: kpis.gamma_sweeps, sub: `Avg C/P Ratio: ${kpis.avg_cp_ratio}x`, color: '#a855f7', border: 'rgba(168,85,247,0.4)' },
            { id: 'BLUE_DOT', label: '🔵 RS BLUE DOT LEADERS', value: kpis.blue_dot_leaders, sub: 'Multi-Timeframe RS Alignment', color: '#38bdf8', border: 'rgba(56,189,248,0.4)' }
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
            <IntradaySessionSparkline intradaySpark={spotlight.intraday_sparkline} height={82} />
            <MultiDayContextSparkline sparkline30d={spotlight.sparkline_30d} isBlueDot={spotlight.is_blue_dot} height={82} />
          </div>
        </div>
      )}

      {/* 3. PLAYBOOK FILTER TABS & SEARCH / SORT CONTROLS */}
      <div
        style={{
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'center',
          flexWrap: 'wrap',
          gap: '12px',
          background: 'rgba(15, 23, 42, 0.85)',
          padding: '12px 16px',
          borderRadius: '12px',
          border: '1px solid rgba(51, 65, 85, 0.6)'
        }}
      >
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: '6px' }}>
          {[
            { id: 'ALL', label: `All Active Signals (${results.length})` },
            { id: 'NEAR_PIVOT', label: `⚡ Flashing Near Pivot (${kpis.near_pivot_count})` },
            { id: 'PMH_BREAKOUT', label: `🌅 PMH Breakout (${kpis.pmh_breakouts ?? 0})` },
            { id: 'ORB_IGNITION', label: `🔥 15m ORB Ignition (${kpis.orb_ignitions})` },
            { id: 'VWAP_RECLAIM', label: `⚓ VWAP Bounce / Reclaim (${kpis.vwap_reclaims})` },
            { id: 'HOD_THRUST', label: `🚀 HOD / PDH Thrust (${kpis.hod_thrusts})` },
            { id: 'GAMMA_SWEEP', label: `⚡ Gamma Call Sweeps (${kpis.gamma_sweeps})` },
            { id: 'LIQUIDITY_SWEEP', label: `🪤 Liquidity Sweep (${kpis.liquidity_sweeps})`, testId: 'tab-liquidity-sweep' },
            { id: 'FVG_GAP', label: `🟩 FVG Gap (${kpis.fvg_gaps})`, testId: 'tab-fvg-gap' },
            { id: 'IFVG_FLIP', label: `🔄 IFVG Flip (${kpis.ifvg_flips})`, testId: 'tab-ifvg-flip' },
            { id: 'BULL_FLAG_COIL', label: `📐 5m Bull Flag (${kpis.bull_flag_coils})` },
            { id: 'PIVOT_APPROACH', label: `🎯 Pivot Coil (${kpis.pivot_approaches})` },
            { id: 'BLUE_DOT', label: `🔵 RS Blue Dot (${kpis.blue_dot_leaders})` }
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
                      <div style={{ fontWeight: 800, color: '#fff' }}>${item.current_price?.toFixed(2)}</div>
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
                      <div style={{ display: 'flex', flexWrap: 'wrap', gap: 4 }}>
                        {(item.confluence_engines || ['Intraday Radar']).slice(0, 3).map((e, idx) => (
                          <span key={idx} style={{ background: 'rgba(56,189,248,0.14)', color: '#7dd3fc', padding: '1px 6px', borderRadius: 4, fontSize: '0.62rem', fontWeight: 700 }}>
                            {e}
                          </span>
                        ))}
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
            const cardFlashCls = getCardFlashClass(item);
            return (
              <div
                key={item.ticker}
                className={cardFlashCls}
                onClick={() => onTickerClick && onTickerClick(item.ticker)}
                style={{
                  background: 'linear-gradient(180deg, rgba(15, 23, 42, 0.95), rgba(9, 14, 28, 0.98))',
                  border:
                    item.pivot_flash_tier === 'BREAKING_NOW'
                      ? '1px solid rgba(16, 185, 129, 0.75)'
                      : item.pivot_flash_tier === 'IMMINENT_COIL'
                      ? '1px solid rgba(245, 158, 11, 0.72)'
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
                    <div style={{ fontSize: '1.18rem', fontWeight: 800, color: '#f8fafc' }}>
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
                  <span style={{ fontFamily: 'monospace', fontSize: '0.68rem', color: '#10b981', fontWeight: 700 }}>
                    RVOL {item.vol_multiplier?.toFixed(2)}x • C/P {item.call_put_ratio?.toFixed(2)}x
                  </span>
                </div>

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

                {/* Sparkline(s): Intraday Session + VWAP + ORB and/or 30D Price + RS Line */}
                {(chartMode === 'intraday' || chartMode === 'dual') && (
                  <IntradaySessionSparkline intradaySpark={item.intraday_sparkline} height={68} />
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
                    <span style={{ fontSize: '0.61rem', fontWeight: 800, color: '#10b981', letterSpacing: '0.05em' }}>
                      🎯 INTRADAY BRACKET PLAN ({tp.reward_risk || 3.2}:1 R/R)
                    </span>
                    <span style={{ fontSize: '0.62rem', color: '#94a3b8', fontFamily: 'monospace' }}>
                      CLV: {Math.round((item.clv || 0.75) * 100)}%
                    </span>
                  </div>

                  <div style={{ display: 'grid', gridTemplateColumns: 'repeat(4, 1fr)', gap: 6, fontFamily: 'monospace', fontSize: '0.72rem' }}>
                    <div>
                      <div style={{ fontSize: '0.55rem', color: '#64748b' }}>TRIGGER</div>
                      <div style={{ fontWeight: 800, color: '#38bdf8' }}>${tp.entry_trigger || item.current_price?.toFixed(2)}</div>
                    </div>
                    <div>
                      <div style={{ fontSize: '0.55rem', color: '#64748b' }}>VWAP/ORB STOP</div>
                      <div style={{ fontWeight: 800, color: '#f43f5e' }}>${tp.stop_loss || (item.current_price * 0.985).toFixed(2)}</div>
                    </div>
                    <div>
                      <div style={{ fontSize: '0.55rem', color: '#64748b' }}>SCALP T1 (1.8R)</div>
                      <div style={{ fontWeight: 800, color: '#10b981' }}>${tp.scalp_target_1 || (item.current_price * 1.02).toFixed(2)}</div>
                    </div>
                    <div>
                      <div style={{ fontSize: '0.55rem', color: '#64748b' }}>RUNNER T2 (3.2R)</div>
                      <div style={{ fontWeight: 800, color: '#fbbf24' }}>${tp.runner_target_2 || (item.current_price * 1.04).toFixed(2)}</div>
                    </div>
                  </div>

                  <div style={{ display: 'flex', gap: 8, marginTop: 8 }}>
                    <button
                      onClick={(e) => handleCopyTicket(e, item)}
                      style={{
                        flex: 1,
                        display: 'flex',
                        alignItems: 'center',
                        justifyContent: 'center',
                        gap: 5,
                        padding: '5px 8px',
                        borderRadius: 6,
                        border: '1px solid rgba(236, 72, 153, 0.45)',
                        background: 'rgba(236, 72, 153, 0.14)',
                        color: '#f9a8d4',
                        fontSize: '0.68rem',
                        fontWeight: 700,
                        cursor: 'pointer'
                      }}
                    >
                      {copiedTicker === item.ticker ? <Check size={12} /> : <Copy size={12} />}
                      {copiedTicker === item.ticker ? 'Ticket Copied!' : 'Copy Intraday Ticket'}
                    </button>

                    {onOpenFundamentals && (
                      <button
                        onClick={(e) => {
                          e.stopPropagation();
                          onOpenFundamentals(item.ticker);
                        }}
                        style={{
                          padding: '5px 10px',
                          borderRadius: 6,
                          border: '1px solid rgba(56, 189, 248, 0.4)',
                          background: 'rgba(56, 189, 248, 0.12)',
                          color: '#7dd3fc',
                          fontSize: '0.68rem',
                          fontWeight: 700,
                          cursor: 'pointer'
                        }}
                      >
                        Fundamentals
                      </button>
                    )}
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
