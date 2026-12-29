import React, { useState, useEffect, useMemo } from 'react';
import {
  Flame, Search, RefreshCw, Info, X, TrendingUp, TrendingDown, Minus,
  Layers, BarChart2, LineChart, Target, ShieldCheck, BookOpen, Filter, Award
} from 'lucide-react';
import './CandlestickScreener.css';

// Reusable crisp SVG schematic for 1-5 candlesticks (Huntraders visual style, zero hotlinks)
export function CandleSchematicSvg({ schematic = [], previousTrend = 'neutral', type = 'neutral', size = 'md' }) {
  const dims = size === 'sm' ? { w: 58, h: 36 } : size === 'lg' ? { w: 170, h: 104 } : { w: 120, h: 72 };
  const padX = size === 'sm' ? 6 : 14;
  const padY = size === 'sm' ? 4 : 8;
  const candles = Array.isArray(schematic) && schematic.length > 0 ? schematic : [{ o: 40, h: 75, l: 25, c: 60 }];
  const n = candles.length;
  const innerW = dims.w - padX * 2;
  const innerH = dims.h - padY * 2;
  const stepX = innerW / Math.max(1, n);
  const bodyW = Math.max(4, Math.min(size === 'sm' ? 9 : 18, stepX * 0.56));

  const yMap = (val) => padY + ((100 - Math.max(0, Math.min(100, Number(val ?? 50)))) / 100) * innerH;

  return (
    <svg width={dims.w} height={dims.h} viewBox={`0 0 ${dims.w} ${dims.h}`} style={{ display: 'block', flexShrink: 0 }}>
      {/* Subtle prior trend indicator on medium/large diagrams */}
      {size !== 'sm' && previousTrend === 'bearish' && (
        <path
          d={`M 4 ${padY + 6} L ${padX - 2} ${padY + innerH * 0.42}`}
          stroke="#ef4444"
          strokeWidth="1.5"
          strokeDasharray="2 2"
          opacity="0.7"
          fill="none"
        />
      )}
      {size !== 'sm' && previousTrend === 'bullish' && (
        <path
          d={`M 4 ${dims.h - padY - 6} L ${padX - 2} ${padY + innerH * 0.58}`}
          stroke="#10b981"
          strokeWidth="1.5"
          strokeDasharray="2 2"
          opacity="0.7"
          fill="none"
        />
      )}
      {candles.map((bar, i) => {
        const cx = padX + stepX * i + stepX / 2;
        const yO = yMap(bar.o);
        const yC = yMap(bar.c);
        const yH = yMap(bar.h);
        const yL = yMap(bar.l);
        const isBull = bar.c > bar.o;
        const isBear = bar.c < bar.o;
        const color = isBull ? '#10b981' : isBear ? '#ef4444' : (type === 'bullish' ? '#34d399' : type === 'bearish' ? '#f87171' : '#94a3b8');
        const topY = Math.min(yO, yC);
        const boxH = Math.max(2, Math.abs(yC - yO));
        return (
          <g key={i}>
            <line x1={cx} y1={yH} x2={cx} y2={yL} stroke={color} strokeWidth={size === 'sm' ? 1.3 : 1.8} />
            {Math.abs(yC - yO) < 1.5 ? (
              <line x1={cx - bodyW / 2} y1={yO} x2={cx + bodyW / 2} y2={yO} stroke={color} strokeWidth={size === 'sm' ? 1.8 : 2.3} />
            ) : (
              <rect
                x={cx - bodyW / 2}
                y={topY}
                width={bodyW}
                height={boxH}
                rx="1.2"
                fill={color}
                stroke={color}
                strokeWidth="0.8"
              />
            )}
          </g>
        );
      })}
    </svg>
  );
}

// 95-Bar Interactive SVG Candlestick Chart for Single-Stock Modal
function StockCandlestickChart({ stockData, selectedMarker, onSelectMarker, showSma20, showSma50, showSma200, showVp }) {
  const candles = stockData?.candles || [];
  const markers = stockData?.historical_markers || [];
  const vp = stockData?.overlays?.vp_63d;

  if (!candles.length) {
    return <div style={{ padding: '2rem', textAlign: 'center', color: '#94a3b8' }}>No candle data available.</div>;
  }

  const W = 720;
  const H = 440;
  const padL = 16;
  const padR = 64;
  const padT = 22;
  const volTop = 342;
  const volH = 66;
  const volBot = volTop + volH;
  const plotW = W - padL - padR;
  const plotH = 310;

  let minP = Math.min(...candles.map((d) => d.low));
  let maxP = Math.max(...candles.map((d) => d.high));
  if (showVp && vp) {
    if (vp.val) minP = Math.min(minP, vp.val);
    if (vp.vah) maxP = Math.max(maxP, vp.vah);
  }
  const span = Math.max(0.01, maxP - minP);
  minP -= span * 0.08;
  maxP += span * 0.08;
  const fullSpan = maxP - minP;

  const maxV = Math.max(1, ...candles.map((d) => Number(d.volume || 0)));
  const lastAvgV = Number(candles[candles.length - 1]?.avg_vol_20d || 0);
  const yVol = (vol) => volBot - (Math.max(0, Number(vol || 0)) / maxV) * volH;

  const xAt = (idx) => padL + ((idx + 0.5) / candles.length) * plotW;
  const yAt = (price) => padT + ((maxP - price) / fullSpan) * plotH;
  const barW = Math.max(2.5, Math.min(8, (plotW / candles.length) * 0.65));

  const buildLinePath = (key) => {
    const pts = [];
    candles.forEach((d, idx) => {
      if (d[key] != null) pts.push(`${pts.length === 0 ? 'M' : 'L'} ${xAt(idx).toFixed(1)} ${yAt(d[key]).toFixed(1)}`);
    });
    return pts.join(' ');
  };

  const buildVolAvgPath = () => {
    const pts = [];
    candles.forEach((d, idx) => {
      if (d.avg_vol_20d != null) pts.push(`${pts.length === 0 ? 'M' : 'L'} ${xAt(idx).toFixed(1)} ${yVol(d.avg_vol_20d).toFixed(1)}`);
    });
    return pts.join(' ');
  };

  const gridTicks = [0, 0.25, 0.5, 0.75, 1].map((t) => minP + t * fullSpan);
  const fmtVol = (vv) => (vv >= 1e6 ? `${(vv / 1e6).toFixed(2)}M` : `${(vv / 1e3).toFixed(0)}K`);

  return (
    <svg viewBox={`0 0 ${W} ${H}`} style={{ width: '100%', height: 'auto', background: '#070d19', borderRadius: '8px', border: '1px solid rgba(148,163,184,0.16)' }}>
      {/* Horizontal grid + right price axis */}
      {gridTicks.map((p, idx) => {
        const y = yAt(p);
        return (
          <g key={idx}>
            <line x1={padL} y1={y} x2={W - padR} y2={y} stroke="rgba(148,163,184,0.12)" strokeDasharray="3 3" />
            <text x={W - padR + 6} y={y + 3} fill="#94a3b8" fontSize="10">${p.toFixed(2)}</text>
          </g>
        );
      })}

      {/* 63D Volume Profile Levels */}
      {showVp && vp && (
        <g opacity="0.85">
          {vp.vah && (
            <>
              <line x1={padL} y1={yAt(vp.vah)} x2={W - padR} y2={yAt(vp.vah)} stroke="#f59e0b" strokeWidth="1" strokeDasharray="5 3" />
              <text x={padL + 4} y={yAt(vp.vah) - 3} fill="#fbbf24" fontSize="9.5" fontWeight="700">63D VAH ${vp.vah}</text>
            </>
          )}
          {vp.poc && (
            <>
              <line x1={padL} y1={yAt(vp.poc)} x2={W - padR} y2={yAt(vp.poc)} stroke="#e879f9" strokeWidth="1.2" strokeDasharray="2 2" />
              <text x={padL + 4} y={yAt(vp.poc) - 3} fill="#e879f9" fontSize="9.5" fontWeight="700">POC ${vp.poc}</text>
            </>
          )}
          {vp.val && (
            <>
              <line x1={padL} y1={yAt(vp.val)} x2={W - padR} y2={yAt(vp.val)} stroke="#10b981" strokeWidth="1" strokeDasharray="5 3" />
              <text x={padL + 4} y={yAt(vp.val) + 10} fill="#34d399" fontSize="9.5" fontWeight="700">63D VAL ${vp.val}</text>
            </>
          )}
        </g>
      )}

      {/* Moving Averages */}
      {showSma20 && <path d={buildLinePath('sma20')} fill="none" stroke="#38bdf8" strokeWidth="1.3" opacity="0.85" />}
      {showSma50 && <path d={buildLinePath('sma50')} fill="none" stroke="#fbbf24" strokeWidth="1.4" opacity="0.85" />}
      {showSma200 && <path d={buildLinePath('sma200')} fill="none" stroke="#f43f5e" strokeWidth="1.5" opacity="0.75" />}

      {/* Candles */}
      {candles.map((bar, idx) => {
        const cx = xAt(idx);
        const isUp = bar.close >= bar.open;
        const col = isUp ? '#10b981' : '#ef4444';
        const yH = yAt(bar.high);
        const yL = yAt(bar.low);
        const yO = yAt(bar.open);
        const yC = yAt(bar.close);
        return (
          <g key={idx}>
            <line x1={cx} y1={yH} x2={cx} y2={yL} stroke={col} strokeWidth="1.1" />
            <rect
              x={cx - barW / 2}
              y={Math.min(yO, yC)}
              width={barW}
              height={Math.max(1.5, Math.abs(yC - yO))}
              fill={col}
            />
          </g>
        );
      })}

      {/* Historical Pattern Markers */}
      {markers.map((m, idx) => {
        const cx = xAt(m.bar_index);
        const isBull = m.type === 'bullish';
        const isBear = m.type === 'bearish';
        const isSelected = selectedMarker && selectedMarker.date === m.date && selectedMarker.pattern_id === m.pattern_id;
        const col = isBull ? '#10b981' : isBear ? '#ef4444' : '#94a3b8';
        const cy = isBear ? yAt(m.high) - 11 : yAt(m.low) + 11;
        return (
          <g key={idx} style={{ cursor: 'pointer' }} onClick={() => onSelectMarker(m)}>
            {isSelected && <circle cx={cx} cy={cy} r="9" fill="none" stroke="#fbbf24" strokeWidth="1.6" />}
            {isBull ? (
              <polygon points={`${cx},${cy - 5} ${cx - 4.5},${cy + 4} ${cx + 4.5},${cy + 4}`} fill={col} stroke="#070d19" strokeWidth="0.7" />
            ) : isBear ? (
              <polygon points={`${cx},${cy + 5} ${cx - 4.5},${cy - 4} ${cx + 4.5},${cy - 4}`} fill={col} stroke="#070d19" strokeWidth="0.7" />
            ) : (
              <circle cx={cx} cy={cy} r="3.5" fill={col} />
            )}
            <title>{`${m.date}: ${m.pattern_name} (${m.reliability}, Conv ${m.conviction})`}</title>
          </g>
        );
      })}

      {/* Volume Histogram + 20D Average Volume Line */}
      <line x1={padL} y1={volTop - 4} x2={W - padR} y2={volTop - 4} stroke="rgba(148,163,184,0.2)" />
      {candles.map((bar, idx) => {
        const cx = xAt(idx);
        const isUp = bar.close >= bar.open;
        const vy = yVol(bar.volume);
        return (
          <rect
            key={`v-${idx}`}
            x={cx - barW / 2}
            y={vy}
            width={barW}
            height={Math.max(1, volBot - vy)}
            fill={isUp ? 'rgba(16, 185, 129, 0.55)' : 'rgba(239, 68, 68, 0.55)'}
          />
        );
      })}
      <path d={buildVolAvgPath()} fill="none" stroke="#fbbf24" strokeWidth="1.2" strokeDasharray="4 2" opacity="0.9" />
      <text x={padL + 4} y={volTop + 8} fill="#fbbf24" fontSize="9.5" fontWeight="700">
        20D Avg Vol: {fmtVol(lastAvgV)}
      </text>
      <text x={W - padR + 6} y={volTop + 10} fill="#94a3b8" fontSize="9.5">
        {fmtVol(maxV)}
      </text>

      {/* X-Axis dates */}
      {[0, Math.floor(candles.length / 3), Math.floor((candles.length * 2) / 3), candles.length - 1]
        .filter((v, i, arr) => v >= 0 && v < candles.length && arr.indexOf(v) === i)
        .map((idx) => (
          <text key={idx} x={xAt(idx)} y={H - 8} textAnchor="middle" fill="#64748b" fontSize="10">
            {candles[idx].date}
          </text>
        ))}
    </svg>
  );
}

const relBadgeClass = (rel) => (rel === 'high' ? 'cs-badge-high' : rel === 'medium' ? 'cs-badge-med' : 'cs-badge-low');
const typeBadgeClass = (t) => (t === 'bullish' ? 'cs-badge-bull' : t === 'bearish' ? 'cs-badge-bear' : 'cs-badge-neut');

export default function CandlestickScreener({ onInspectDeepChart, onInspectMarketProfile, onInspectFootprint }) {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [calibrating, setCalibrating] = useState(false);
  const [error, setError] = useState(null);

  // View mode: 'scanner' | 'library'
  const [viewMode, setViewMode] = useState('scanner');

  // 6-Axis Huntraders Filters
  const [filterType, setFilterType] = useState('all'); // 'all' | 'bullish' | 'bearish' | 'neutral'
  const [filterReliability, setFilterReliability] = useState('all'); // 'all' | 'high' | 'medium' | 'low'
  const [relSource, setRelSource] = useState('textbook'); // 'textbook' | 'empirical'
  const [filterRole, setFilterRole] = useState('all'); // 'all' | 'reversal' | 'continuation' | 'neutral'
  const [filterBars, setFilterBars] = useState('all'); // 'all' | 1 | 2 | 3 | 4 | 5
  const [filterPrevTrend, setFilterPrevTrend] = useState('all'); // 'all' | 'bearish' | 'bullish' | 'neutral'
  const [filterPatternId, setFilterPatternId] = useState('all');

  // Institutional quick toggles
  const [minAvgVolM, setMinAvgVolM] = useState(0); // 0 | 0.5 | 1 | 2 | 5 | 10 (Millions shares 20D avg)
  const [onlyVolConfirmed, setOnlyVolConfirmed] = useState(false);
  const [onlyHighConv, setOnlyHighConv] = useState(false);
  const [onlyKeyLevel, setOnlyKeyLevel] = useState(false);
  const [onlyVolSurge, setOnlyVolSurge] = useState(false);
  const [onlyEmpEdge, setOnlyEmpEdge] = useState(false);
  const [searchQuery, setSearchQuery] = useState('');
  const [inspectInput, setInspectInput] = useState('');

  // Sorting & pagination
  const [sortKey, setSortKey] = useState('conviction');
  const [sortDir, setSortDir] = useState('desc');
  const [visibleCount, setVisibleCount] = useState(100);

  // Modals
  const [activeStock, setActiveStock] = useState(null);
  const [modalLoading, setModalLoading] = useState(false);
  const [selectedMarker, setSelectedMarker] = useState(null);
  const [showSma20, setShowSma20] = useState(true);
  const [showSma50, setShowSma50] = useState(true);
  const [showSma200, setShowSma200] = useState(false);
  const [showVp, setShowVp] = useState(true);
  const [showInfoGuide, setShowInfoGuide] = useState(false);
  const [guideTab, setGuideTab] = useState('taxonomy');

  const loadSummary = async (force = false) => {
    if (force) setRefreshing(true);
    else setLoading(true);
    setError(null);
    try {
      const res = await fetch(`/api/candlestick/summary?refresh=${force ? 'true' : 'false'}`);
      if (!res.ok) throw new Error(`HTTP ${res.status}: Failed to load candlestick engine`);
      const json = await res.json();
      setData(json);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  };

  useEffect(() => {
    loadSummary(false);
  }, []);

  const handleRecalibrate = async () => {
    setCalibrating(true);
    try {
      const res = await fetch('/api/candlestick/calibrate', { method: 'POST' });
      if (!res.ok) throw new Error(`HTTP ${res.status}: Calibration failed`);
      const json = await res.json();
      if (json.screener) setData(json.screener);
    } catch (err) {
      setError(err.message);
    } finally {
      setCalibrating(false);
    }
  };

  const openStockModal = async (ticker, focusPatternId = null) => {
    if (!ticker) return;
    const sym = ticker.toUpperCase().trim();
    setModalLoading(true);
    setActiveStock({ ticker: sym, loading: true });
    setSelectedMarker(null);
    try {
      const res = await fetch(`/api/candlestick/stock_analysis?ticker=${encodeURIComponent(sym)}`);
      if (!res.ok) throw new Error(`Could not load candlestick analysis for ${sym}`);
      const json = await res.json();
      setActiveStock(json);
      if (focusPatternId && Array.isArray(json.active_patterns)) {
        const match = json.active_patterns.find((p) => p.pattern_id === focusPatternId);
        if (match) setSelectedMarker(match);
        else if (json.historical_markers?.length) setSelectedMarker(json.historical_markers[json.historical_markers.length - 1]);
      } else if (json.active_patterns?.length) {
        setSelectedMarker(json.active_patterns[0]);
      } else if (json.historical_markers?.length) {
        setSelectedMarker(json.historical_markers[json.historical_markers.length - 1]);
      }
    } catch (err) {
      setActiveStock({ ticker: sym, error: err.message });
    } finally {
      setModalLoading(false);
    }
  };

  const handleInspectSubmit = (e) => {
    e.preventDefault();
    if (inspectInput.trim()) openStockModal(inspectInput.trim());
  };

  const handleSort = (key) => {
    if (sortKey === key) setSortDir((d) => (d === 'desc' ? 'asc' : 'desc'));
    else {
      setSortKey(key);
      setSortDir(key === 'ticker' || key === 'pattern_name' ? 'asc' : 'desc');
    }
  };

  const matches = data?.matches || [];
  const catalog = data?.catalog || [];
  const posture = data?.posture;

  // Filtered Live Matches
  const filteredMatches = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    const list = matches.filter((m) => {
      if (filterType !== 'all' && m.type !== filterType) return false;
      const relVal = relSource === 'empirical' ? m.empirical_reliability : m.reliability;
      if (filterReliability !== 'all' && relVal !== filterReliability) return false;
      if (filterRole !== 'all' && m.role !== filterRole) return false;
      if (filterBars !== 'all' && Number(m.bar_quantity) !== Number(filterBars)) return false;
      if (filterPrevTrend !== 'all' && m.previous_trend !== filterPrevTrend) return false;
      if (filterPatternId !== 'all' && m.pattern_id !== filterPatternId) return false;
      if (onlyHighConv && Number(m.conviction || 0) < 75) return false;
      if (onlyKeyLevel && !m.at_key_level) return false;
      if (onlyVolSurge && Number(m.rvol || 0) < 1.3) return false;
      if (onlyVolConfirmed && !m.vol_confirmed) return false;
      if (minAvgVolM > 0 && Number(m.avg_vol_20d_m || 0) < minAvgVolM) return false;
      if (onlyEmpEdge && Number(m.win_rate_10d || 0) < 55) return false;
      if (q) {
        const hitTicker = (m.ticker || '').toLowerCase().includes(q);
        const hitPat = (m.pattern_name || '').toLowerCase().includes(q);
        const hitBadge = (m.confluence_badges || []).some((b) => String(b).toLowerCase().includes(q));
        if (!hitTicker && !hitPat && !hitBadge) return false;
      }
      return true;
    });

    list.sort((a, b) => {
      const av = a[sortKey];
      const bv = b[sortKey];
      if (typeof av === 'string' || typeof bv === 'string') {
        const cmp = String(av || '').localeCompare(String(bv || ''));
        return sortDir === 'asc' ? cmp : -cmp;
      }
      const diff = Number(av || 0) - Number(bv || 0);
      return sortDir === 'asc' ? diff : -diff;
    });
    return list;
  }, [
    matches, filterType, filterReliability, relSource, filterRole, filterBars, filterPrevTrend,
    filterPatternId, onlyHighConv, onlyKeyLevel, onlyVolSurge, onlyVolConfirmed, minAvgVolM, onlyEmpEdge, searchQuery, sortKey, sortDir
  ]);

  // Filtered Pattern Library Catalog
  const filteredCatalog = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    return catalog.filter((p) => {
      if (filterType !== 'all' && p.type !== filterType) return false;
      const relVal = relSource === 'empirical' ? p.empirical_reliability : p.reliability;
      if (filterReliability !== 'all' && relVal !== filterReliability) return false;
      if (filterRole !== 'all' && p.role !== filterRole) return false;
      if (filterBars !== 'all' && Number(p.bar_quantity) !== Number(filterBars)) return false;
      if (filterPrevTrend !== 'all' && p.previous_trend !== filterPrevTrend) return false;
      if (q && !(p.name || '').toLowerCase().includes(q) && !(p.summary || '').toLowerCase().includes(q)) return false;
      return true;
    });
  }, [catalog, filterType, filterReliability, relSource, filterRole, filterBars, filterPrevTrend, searchQuery]);

  useEffect(() => {
    setVisibleCount(100);
  }, [filterType, filterReliability, relSource, filterRole, filterBars, filterPrevTrend, filterPatternId, onlyHighConv, onlyKeyLevel, onlyVolSurge, onlyVolConfirmed, minAvgVolM, onlyEmpEdge, searchQuery]);

  const displayedMatches = useMemo(() => filteredMatches.slice(0, visibleCount), [filteredMatches, visibleCount]);

  const resetAllFilters = () => {
    setFilterType('all');
    setFilterReliability('all');
    setFilterRole('all');
    setFilterBars('all');
    setFilterPrevTrend('all');
    setFilterPatternId('all');
    setMinAvgVolM(0);
    setOnlyVolConfirmed(false);
    setOnlyHighConv(false);
    setOnlyKeyLevel(false);
    setOnlyVolSurge(false);
    setOnlyEmpEdge(false);
    setSearchQuery('');
  };

  const activePatternObj = useMemo(() => catalog.find((p) => p.id === filterPatternId), [catalog, filterPatternId]);

  const sortArrow = (k) => (sortKey === k ? (sortDir === 'desc' ? ' ▼' : ' ▲') : '');

  return (
    <div className="cs-container">
      {/* Hero Header */}
      <div className="cs-hero">
        <div className="cs-hero-top">
          <div className="cs-title-area">
            <h1>
              <Flame size={26} color="#f59e0b" /> Candlestick Pattern Engine 🕯️
            </h1>
            <div className="cs-subtitle">
              <span>{posture?.total_scanned || 0} Liquid Equities</span>
              <span>•</span>
              <span>{catalog.length || 90}-Pattern Huntraders 6-Axis Taxonomy</span>
              <span>•</span>
              <span>
                Backtest Proof: {posture?.calibration_meta?.sample_size || 350}-Stock 2Y ({(posture?.calibration_meta?.total_signals_tested || 0).toLocaleString()} signals)
              </span>
              {posture?.live_rth_active && (
                <span style={{ background: 'rgba(16,185,129,0.18)', color: '#34d399', border: '1px solid rgba(16,185,129,0.45)', padding: '1px 7px', borderRadius: '999px', fontSize: '0.7rem', fontWeight: 800 }}>
                  ● LIVE RTH
                </span>
              )}
            </div>
          </div>

          <div className="cs-actions">
            <form className="cs-search-form" onSubmit={handleInspectSubmit}>
              <Search size={14} color="#94a3b8" />
              <input
                type="text"
                placeholder="Inspect Ticker..."
                value={inspectInput}
                onChange={(e) => setInspectInput(e.target.value)}
              />
            </form>
            <button className="cs-btn cs-btn-guide" onClick={() => setShowInfoGuide(true)}>
              <Info size={15} /> Candlestick Master Guide 📖
            </button>
            <button className="cs-btn cs-btn-cal" onClick={handleRecalibrate} disabled={calibrating || refreshing}>
              <Award size={15} className={calibrating ? 'spin-animation' : ''} />
              {calibrating ? 'Calibrating 350 Stocks...' : 'Re-Calibrate'}
            </button>
            <button className="cs-btn cs-btn-primary" onClick={() => loadSummary(true)} disabled={loading || refreshing}>
              <RefreshCw size={15} className={refreshing ? 'spin-animation' : ''} />
              {refreshing ? 'Scanning 90 Patterns...' : 'Rescan Market'}
            </button>
          </div>
        </div>

        {posture && (
          <div className="cs-posture-row">
            <div>
              <div className="cs-breadth-labels">
                <span style={{ color: '#34d399' }}>Bullish Signals: {posture.bullish_count} ({posture.bullish_pct}%)</span>
                <span style={{ color: '#94a3b8' }}>Neutral: {posture.neutral_count}</span>
                <span style={{ color: '#f87171' }}>Bearish: {posture.bearish_count} ({(100 - posture.bullish_pct).toFixed(1)}%)</span>
              </div>
              <div className="cs-breadth-track">
                <div style={{ width: `${posture.bullish_pct}%`, background: 'linear-gradient(90deg, #059669, #34d399)' }} />
                <div style={{ width: `${100 - posture.bullish_pct}%`, background: 'linear-gradient(90deg, #dc2626, #f87171)' }} />
              </div>
            </div>
            <div className="cs-stat-chips">
              <div className="cs-chip">🕯️ Active Matches: {posture.total_matches} ({posture.unique_tickers} tickers)</div>
              <div className="cs-chip" style={{ borderColor: 'rgba(251,191,36,0.4)', color: '#fbbf24' }}>⭐ High Reliability: {posture.high_reliability_count}</div>
              <div className="cs-chip" style={{ borderColor: 'rgba(16,185,129,0.4)', color: '#6ee7b7' }}>🎯 High Conv ≥75: {posture.high_conviction_count}</div>
              <div className="cs-chip" style={{ borderColor: 'rgba(56,189,248,0.4)', color: '#7dd3fc' }}>🧱 At Key Level: {posture.key_level_count}</div>
              <div className="cs-chip">🔊 Vol Confirmed (VSA): {posture.vol_confirmed_count ?? posture.volume_surge_count}</div>
              <div className="cs-chip">💧 Avg Vol ≥2M: {posture.liquid_2m_count ?? 0}</div>
            </div>
          </div>
        )}
      </div>

      {/* View Switcher & Pattern Filter Indicator */}
      <div className="cs-view-switch">
        <div className="cs-view-tabs">
          <button className={`cs-view-tab ${viewMode === 'scanner' ? 'active' : ''}`} onClick={() => setViewMode('scanner')}>
            <BarChart2 size={15} /> Live Scanner ({filteredMatches.length})
          </button>
          <button className={`cs-view-tab ${viewMode === 'library' ? 'active' : ''}`} onClick={() => setViewMode('library')}>
            <BookOpen size={15} /> Pattern Library ({filteredCatalog.length} / {catalog.length || 90})
          </button>
        </div>

        <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', flexWrap: 'wrap' }}>
          {activePatternObj && (
            <span className="cs-badge cs-badge-high" style={{ padding: '0.32rem 0.65rem', fontSize: '0.76rem' }}>
              Pattern: {activePatternObj.name}
              <X size={13} style={{ cursor: 'pointer', marginLeft: '4px' }} onClick={() => setFilterPatternId('all')} />
            </span>
          )}
          <button className="cs-pill" onClick={resetAllFilters}>Reset All Filters</button>
        </div>
      </div>

      {/* Huntraders 6-Axis Filter Matrix */}
      <div className="cs-filter-matrix">
        <div className="cs-filter-grid">
          <div className="cs-filter-group">
            <div className="cs-filter-label">1. Type</div>
            <div className="cs-pill-row">
              {['all', 'bullish', 'bearish', 'neutral'].map((t) => (
                <button
                  key={t}
                  className={`cs-pill ${filterType === t ? (t === 'bullish' ? 'active-bull' : t === 'bearish' ? 'active-bear' : 'active') : ''}`}
                  onClick={() => setFilterType(t)}
                >
                  {t === 'all' ? 'All Types' : t.charAt(0).toUpperCase() + t.slice(1)}
                </button>
              ))}
            </div>
          </div>

          <div className="cs-filter-group">
            <div className="cs-filter-label">
              <span>2. Reliability</span>
              <span
                style={{ cursor: 'pointer', color: '#38bdf8', textTransform: 'none' }}
                onClick={() => setRelSource((s) => (s === 'textbook' ? 'empirical' : 'textbook'))}
                title="Switch between classic Huntraders textbook reliability and our 350-stock empirical lakehouse calibration"
              >
                Mode: <b>{relSource === 'textbook' ? 'Textbook' : 'Empirical 10D'}</b> ⇄
              </span>
            </div>
            <div className="cs-pill-row">
              {['all', 'high', 'medium', 'low'].map((r) => (
                <button
                  key={r}
                  className={`cs-pill ${filterReliability === r ? 'active' : ''}`}
                  onClick={() => setFilterReliability(r)}
                >
                  {r === 'all' ? 'All' : r.charAt(0).toUpperCase() + r.slice(1)}
                </button>
              ))}
            </div>
          </div>

          <div className="cs-filter-group">
            <div className="cs-filter-label">3. Role</div>
            <div className="cs-pill-row">
              {['all', 'reversal', 'continuation', 'neutral'].map((role) => (
                <button
                  key={role}
                  className={`cs-pill ${filterRole === role ? 'active-cyan' : ''}`}
                  onClick={() => setFilterRole(role)}
                >
                  {role === 'all' ? 'All Roles' : role.charAt(0).toUpperCase() + role.slice(1)}
                </button>
              ))}
            </div>
          </div>

          <div className="cs-filter-group">
            <div className="cs-filter-label">4. Candle Count (Bars)</div>
            <div className="cs-pill-row">
              {['all', 1, 2, 3, 4, 5].map((b) => (
                <button
                  key={b}
                  className={`cs-pill ${filterBars === b ? 'active' : ''}`}
                  onClick={() => setFilterBars(b)}
                >
                  {b === 'all' ? 'All' : `${b}B`}
                </button>
              ))}
            </div>
          </div>

          <div className="cs-filter-group">
            <div className="cs-filter-label">5. Previous Trend</div>
            <div className="cs-pill-row">
              {['all', 'bearish', 'bullish', 'neutral'].map((pt) => (
                <button
                  key={pt}
                  className={`cs-pill ${filterPrevTrend === pt ? 'active-cyan' : ''}`}
                  onClick={() => setFilterPrevTrend(pt)}
                >
                  {pt === 'all' ? 'Any' : pt.charAt(0).toUpperCase() + pt.slice(1)}
                </button>
              ))}
            </div>
          </div>

          <div className="cs-filter-group">
            <div className="cs-filter-label">6. Daily Avg Volume (20D)</div>
            <div className="cs-pill-row">
              {[
                [0, 'All'],
                [0.5, '≥ 500K'],
                [1, '≥ 1M'],
                [2, '≥ 2M'],
                [5, '≥ 5M'],
                [10, '≥ 10M'],
              ].map(([val, lbl]) => (
                <button
                  key={val}
                  className={`cs-pill ${minAvgVolM === val ? 'active-bull' : ''}`}
                  onClick={() => setMinAvgVolM(val)}
                >
                  {lbl}
                </button>
              ))}
            </div>
          </div>
        </div>

        <div className="cs-filter-bottom">
          <div className="cs-pill-row">
            <span style={{ fontSize: '0.73rem', color: '#94a3b8', fontWeight: 700, alignSelf: 'center', marginRight: '4px' }}>
              <Filter size={12} style={{ verticalAlign: 'middle' }} /> Confluence:
            </span>
            <button className={`cs-pill ${onlyVolConfirmed ? 'active-bull' : ''}`} onClick={() => setOnlyVolConfirmed((v) => !v)}>
              Vol Confirmed (VSA)
            </button>
            <button className={`cs-pill ${onlyHighConv ? 'active-bull' : ''}`} onClick={() => setOnlyHighConv((v) => !v)}>
              High Conviction ≥ 75
            </button>
            <button className={`cs-pill ${onlyKeyLevel ? 'active-cyan' : ''}`} onClick={() => setOnlyKeyLevel((v) => !v)}>
              At Key Level (SMA / VP)
            </button>
            <button className={`cs-pill ${onlyVolSurge ? 'active' : ''}`} onClick={() => setOnlyVolSurge((v) => !v)}>
              Vol Surge ≥ 1.3x
            </button>
            <button className={`cs-pill ${onlyEmpEdge ? 'active-bull' : ''}`} onClick={() => setOnlyEmpEdge((v) => !v)}>
              Empirical WR ≥ 55%
            </button>
          </div>

          <input
            type="text"
            className="cs-inline-search"
            placeholder="Filter ticker, pattern, or level..."
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
          />
        </div>
      </div>

      {/* Loading / Error states */}
      {loading && (
        <div className="cs-panel" style={{ textAlign: 'center', padding: '3rem' }}>
          <RefreshCw size={28} className="spin-animation" color="#fbbf24" />
          <div style={{ marginTop: '0.75rem', fontWeight: 600 }}>Loading 90-pattern Candlestick Engine & empirical backtest...</div>
        </div>
      )}

      {error && !loading && (
        <div className="cs-panel" style={{ borderColor: 'rgba(239,68,68,0.5)', color: '#fca5a5' }}>
          Error: {error}
        </div>
      )}

      {/* VIEW 1: LIVE SCANNER TABLE */}
      {!loading && !error && viewMode === 'scanner' && (
        <>
          <div className="cs-table-wrap">
            <table className="cs-table">
              <thead>
                <tr>
                  <th className="sortable" onClick={() => handleSort('ticker')}>Ticker{sortArrow('ticker')}</th>
                  <th>Pattern & Schematic</th>
                  <th>Taxonomy (Role / Rel / Bars)</th>
                  <th className="sortable" onClick={() => handleSort('win_rate_10d')}>Empirical 10D{sortArrow('win_rate_10d')}</th>
                  <th>Location & VSA Confluence</th>
                  <th className="sortable" onClick={() => handleSort('avg_vol_20d_m')}>Avg Vol &amp; RVOL{sortArrow('avg_vol_20d_m')}</th>
                  <th className="sortable" onClick={() => handleSort('conviction')}>Conviction{sortArrow('conviction')}</th>
                  <th>Trigger / Stop / 2R</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {displayedMatches.length === 0 ? (
                  <tr>
                    <td colSpan="9" style={{ textAlign: 'center', padding: '2.5rem', color: '#94a3b8' }}>
                      No live signals matched these filters. Try relaxing Reliability, Bar Count, or Confluence toggles.
                    </td>
                  </tr>
                ) : (
                  displayedMatches.map((m, idx) => (
                    <tr key={`${m.ticker}-${m.pattern_id}-${idx}`} onClick={() => openStockModal(m.ticker, m.pattern_id)}>
                      <td>
                        <div style={{ fontWeight: 800, fontSize: '0.94rem', color: '#f8fafc' }}>{m.ticker}</div>
                        <div style={{ fontSize: '0.76rem', color: '#94a3b8' }}>
                          ${Number(m.price).toFixed(2)}{' '}
                          <span style={{ color: m.change_1d_pct >= 0 ? '#34d399' : '#f87171', fontWeight: 700 }}>
                            {m.change_1d_pct >= 0 ? '+' : ''}{Number(m.change_1d_pct).toFixed(2)}%
                          </span>
                        </div>
                      </td>
                      <td>
                        <div style={{ display: 'flex', alignItems: 'center', gap: '0.6rem' }}>
                          <CandleSchematicSvg schematic={m.schematic} previousTrend={m.previous_trend} type={m.type} size="sm" />
                          <div>
                            <div style={{ fontWeight: 700, color: '#f8fafc' }}>{m.pattern_name}</div>
                            {m.all_ticker_patterns && m.all_ticker_patterns.length > 0 && (
                              <div style={{ fontSize: '0.7rem', color: '#94a3b8' }}>
                                +{m.all_ticker_patterns.length} other ({m.all_ticker_patterns[0]})
                              </div>
                            )}
                          </div>
                        </div>
                      </td>
                      <td>
                        <div style={{ display: 'flex', flexWrap: 'wrap', gap: '4px' }}>
                          <span className={`cs-badge ${typeBadgeClass(m.type)}`}>{m.type}</span>
                          <span className={`cs-badge ${relBadgeClass(relSource === 'empirical' ? m.empirical_reliability : m.reliability)}`}>
                            {relSource === 'empirical' ? `Emp:${m.empirical_reliability}` : m.reliability}
                          </span>
                          <span className="cs-badge cs-badge-neut">{m.role}</span>
                          <span className="cs-badge cs-badge-neut">{m.bar_quantity}B</span>
                        </div>
                      </td>
                      <td>
                        <div style={{ fontWeight: 700, color: m.win_rate_10d >= 55 ? '#34d399' : m.win_rate_10d >= 50 ? '#fbbf24' : '#f87171' }}>
                          {m.win_rate_10d}% WR
                        </div>
                        <div style={{ fontSize: '0.73rem', color: '#94a3b8' }}>
                          {m.avg_ret_10d >= 0 ? '+' : ''}{m.avg_ret_10d}% · PF {m.profit_factor_10d} (N={m.sample_n})
                        </div>
                      </td>
                      <td>
                        <div style={{ display: 'flex', flexWrap: 'wrap', gap: '4px', maxWidth: '230px' }}>
                          {(m.confluence_badges || []).length > 0 ? (
                            m.confluence_badges.map((b, i) => (
                              <span key={i} className="cs-badge cs-badge-conf">{b}</span>
                            ))
                          ) : (
                            <span style={{ fontSize: '0.73rem', color: '#64748b' }}>No nearby SMA/VP level</span>
                          )}
                        </div>
                      </td>
                      <td>
                        <div style={{ fontWeight: 800, color: '#e2e8f0', fontFamily: 'monospace' }}>
                          {Number(m.avg_vol_20d_m || 0).toFixed(2)}M{' '}
                          <span style={{ fontSize: '0.72rem', fontWeight: 600, color: '#94a3b8' }}>
                            (${Number(m.dollar_vol_m || 0).toFixed(0)}M/d)
                          </span>
                        </div>
                        <div style={{ display: 'flex', alignItems: 'center', gap: '4px', marginTop: '3px', flexWrap: 'wrap' }}>
                          <span
                            className={`cs-badge ${m.vol_confirmed ? 'cs-badge-bull' : m.volume_signal === 'WEAK_VOL' ? 'cs-badge-bear' : 'cs-badge-neut'}`}
                            style={{ fontSize: '0.67rem', textTransform: 'none' }}
                          >
                            {m.volume_label || `RVOL ${Number(m.rvol).toFixed(2)}x`}
                          </span>
                          <span style={{ fontSize: '0.69rem', color: '#94a3b8' }}>CLV {m.clv_pct}%</span>
                        </div>
                      </td>
                      <td>
                        <div style={{ display: 'flex', alignItems: 'center', gap: '0.45rem' }}>
                          <span style={{ fontWeight: 800, color: m.conviction >= 75 ? '#34d399' : m.conviction >= 58 ? '#fbbf24' : '#cbd5e1' }}>
                            {m.conviction}
                          </span>
                          <div className="cs-conv-bar">
                            <div
                              style={{
                                width: `${m.conviction}%`,
                                height: '100%',
                                background: m.conviction >= 75 ? '#10b981' : m.conviction >= 58 ? '#f59e0b' : '#64748b',
                              }}
                            />
                          </div>
                        </div>
                      </td>
                      <td>
                        <div style={{ fontSize: '0.75rem', fontFamily: 'monospace', lineHeight: 1.35 }}>
                          <div>Trig: <b style={{ color: '#e2e8f0' }}>${m.trigger_price}</b></div>
                          <div>Stop: <b style={{ color: '#f87171' }}>${m.stop_price}</b> <span style={{ color: '#94a3b8' }}>(-{m.risk_pct}%)</span></div>
                          <div>2R: <b style={{ color: '#34d399' }}>${m.target_2r}</b></div>
                        </div>
                      </td>
                      <td onClick={(e) => e.stopPropagation()}>
                        <div style={{ display: 'flex', gap: '4px' }}>
                          <button className="cs-pill" onClick={() => openStockModal(m.ticker, m.pattern_id)} title="Inspect Candlestick Chart">
                            Chart
                          </button>
                          {onInspectDeepChart && (
                            <button className="cs-pill" onClick={() => onInspectDeepChart(m.ticker)} title="Open Deep Chart">
                              Deep
                            </button>
                          )}
                          {onInspectMarketProfile && (
                            <button className="cs-pill" onClick={() => onInspectMarketProfile(m.ticker)} title="Open Market Profile">
                              MP
                            </button>
                          )}
                          {onInspectFootprint && (
                            <button className="cs-pill" onClick={() => onInspectFootprint(m.ticker)} title="Open Footprint">
                              FP
                            </button>
                          )}
                        </div>
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>

          {filteredMatches.length > visibleCount && (
            <div style={{ display: 'flex', justifyContent: 'center', gap: '0.75rem', marginTop: '1rem' }}>
              <button className="cs-btn" onClick={() => setVisibleCount((c) => c + 100)}>
                Load +100 More ({visibleCount} / {filteredMatches.length})
              </button>
              <button className="cs-btn cs-btn-primary" onClick={() => setVisibleCount(filteredMatches.length)}>
                Show All {filteredMatches.length}
              </button>
            </div>
          )}
        </>
      )}

      {/* VIEW 2: HUNTRADERS-STYLE 90-PATTERN LIBRARY */}
      {!loading && !error && viewMode === 'library' && (
        <div className="cs-library-grid">
          {filteredCatalog.map((pat) => {
            const cal = pat.calibration || {};
            const activeRel = relSource === 'empirical' ? pat.empirical_reliability : pat.reliability;
            return (
              <div
                key={pat.id}
                className="cs-lib-card"
                onClick={() => {
                  setFilterPatternId(pat.id);
                  setViewMode('scanner');
                }}
              >
                <div className="cs-lib-head">
                  <div>
                    <div style={{ fontWeight: 800, color: '#f8fafc', fontSize: '0.94rem' }}>{pat.name}</div>
                    <div style={{ fontSize: '0.73rem', color: '#94a3b8', marginTop: '2px' }}>
                      Prev: {pat.previous_trend} → Exp: {pat.expected_trend}
                    </div>
                  </div>
                  <span
                    className="cs-badge"
                    style={{
                      background: pat.live_count > 0 ? 'rgba(245,158,11,0.2)' : 'rgba(30,41,59,0.8)',
                      color: pat.live_count > 0 ? '#fbbf24' : '#64748b',
                      border: `1px solid ${pat.live_count > 0 ? 'rgba(245,158,11,0.45)' : 'rgba(148,163,184,0.2)'}`,
                    }}
                  >
                    {pat.live_count} live
                  </span>
                </div>

                <div className="cs-lib-schematic">
                  <CandleSchematicSvg schematic={pat.schematic} previousTrend={pat.previous_trend} type={pat.type} size="md" />
                </div>

                <div style={{ display: 'flex', flexWrap: 'wrap', gap: '4px' }}>
                  <span className={`cs-badge ${typeBadgeClass(pat.type)}`}>{pat.type}</span>
                  <span className={`cs-badge ${relBadgeClass(activeRel)}`}>{activeRel} rel</span>
                  <span className="cs-badge cs-badge-neut">{pat.role}</span>
                  <span className="cs-badge cs-badge-neut">{pat.bar_quantity} bar{pat.bar_quantity > 1 ? 's' : ''}</span>
                </div>

                <div style={{ fontSize: '0.77rem', color: '#cbd5e1', lineHeight: 1.4 }}>{pat.summary}</div>

                <div style={{ marginTop: 'auto', paddingTop: '0.45rem', borderTop: '1px solid rgba(148,163,184,0.14)', display: 'flex', justifyContent: 'space-between', fontSize: '0.73rem', color: '#94a3b8' }}>
                  <span>2Y WR: <b style={{ color: (cal.win_rate_10d || 0) >= 55 ? '#34d399' : '#e2e8f0' }}>{cal.win_rate_10d ?? '—'}%</b></span>
                  <span>10D Avg: <b style={{ color: (cal.avg_ret_10d || 0) > 0 ? '#34d399' : '#f87171' }}>{cal.avg_ret_10d ?? '—'}%</b></span>
                  <span>N={cal.occurrences ?? 0}</span>
                </div>
              </div>
            );
          })}
        </div>
      )}

      {/* DEEP SINGLE-STOCK INSPECTION MODAL */}
      {activeStock && (
        <div className="cs-modal-backdrop" onClick={() => setActiveStock(null)}>
          <div className="cs-modal" onClick={(e) => e.stopPropagation()}>
            <div className="cs-modal-header">
              <div>
                <h2 style={{ margin: 0, display: 'flex', alignItems: 'center', gap: '0.6rem', fontSize: '1.35rem' }}>
                  <span>{activeStock.ticker}</span>
                  {activeStock.price != null && (
                    <span style={{ fontSize: '1rem', color: '#94a3b8', fontWeight: 600 }}>
                      ${Number(activeStock.price).toFixed(2)}{' '}
                      <span style={{ color: activeStock.change_1d_pct >= 0 ? '#34d399' : '#f87171' }}>
                        ({activeStock.change_1d_pct >= 0 ? '+' : ''}{activeStock.change_1d_pct}%)
                      </span>
                    </span>
                  )}
                </h2>
                {!activeStock.loading && !activeStock.error && (
                  <div style={{ fontSize: '0.79rem', color: '#94a3b8', marginTop: '0.25rem', display: 'flex', gap: '0.6rem', flexWrap: 'wrap' }}>
                    <span>Prior Context: <b style={{ color: '#e2e8f0' }}>{activeStock.prior_context_detected}</b></span>
                    <span>•</span>
                    <span>RVOL: <b style={{ color: '#fbbf24' }}>{activeStock.rvol}x</b></span>
                    <span>•</span>
                    <span>RSI(14): <b>{activeStock.rsi14}</b></span>
                    <span>•</span>
                    <span>ATR(14): <b>${activeStock.atr14}</b></span>
                  </div>
                )}
              </div>

              <div style={{ display: 'flex', gap: '0.45rem', alignItems: 'center' }}>
                {onInspectDeepChart && (
                  <button className="cs-btn" onClick={() => { setActiveStock(null); onInspectDeepChart(activeStock.ticker); }}>
                    <LineChart size={14} /> Deep Chart
                  </button>
                )}
                {onInspectMarketProfile && (
                  <button className="cs-btn" onClick={() => { setActiveStock(null); onInspectMarketProfile(activeStock.ticker); }}>
                    <Layers size={14} /> Market Profile
                  </button>
                )}
                {onInspectFootprint && (
                  <button className="cs-btn" onClick={() => { setActiveStock(null); onInspectFootprint(activeStock.ticker); }}>
                    <BarChart2 size={14} /> Footprint
                  </button>
                )}
                <button className="cs-btn" onClick={() => setActiveStock(null)}>
                  <X size={16} />
                </button>
              </div>
            </div>

            {modalLoading ? (
              <div style={{ textAlign: 'center', padding: '3rem' }}>
                <RefreshCw size={26} className="spin-animation" color="#fbbf24" />
                <div style={{ marginTop: '0.75rem' }}>Running 90-pattern historical scan on {activeStock.ticker}...</div>
              </div>
            ) : activeStock.error ? (
              <div className="cs-panel" style={{ color: '#fca5a5' }}>{activeStock.error}</div>
            ) : (
              <div className="cs-modal-body">
                {/* Left: Interactive 95-bar OHLC Chart + Historical Markers */}
                <div className="cs-panel">
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.5rem', marginBottom: '0.6rem' }}>
                    <strong style={{ fontSize: '0.86rem' }}>95-Session Price & Pattern Markers (▲ Bull / ▼ Bear)</strong>
                    <div className="cs-pill-row">
                      <button className={`cs-pill ${showSma20 ? 'active-cyan' : ''}`} onClick={() => setShowSma20((v) => !v)}>SMA 20</button>
                      <button className={`cs-pill ${showSma50 ? 'active' : ''}`} onClick={() => setShowSma50((v) => !v)}>SMA 50</button>
                      <button className={`cs-pill ${showSma200 ? 'active-bear' : ''}`} onClick={() => setShowSma200((v) => !v)}>SMA 200</button>
                      <button className={`cs-pill ${showVp ? 'active-bull' : ''}`} onClick={() => setShowVp((v) => !v)}>63D VP</button>
                    </div>
                  </div>

                  <StockCandlestickChart
                    stockData={activeStock}
                    selectedMarker={selectedMarker}
                    onSelectMarker={setSelectedMarker}
                    showSma20={showSma20}
                    showSma50={showSma50}
                    showSma200={showSma200}
                    showVp={showVp}
                  />

                  <div style={{ marginTop: '0.65rem', fontSize: '0.76rem', color: '#94a3b8' }}>
                    Recent 60-Session Signals ({activeStock.historical_markers?.length || 0} bars triggered — click any chip or chart triangle):
                    <div style={{ display: 'flex', flexWrap: 'wrap', gap: '4px', marginTop: '0.4rem', maxHeight: '86px', overflowY: 'auto' }}>
                      {[...(activeStock.historical_markers || [])].reverse().slice(0, 16).map((m, i) => (
                        <button
                          key={i}
                          className={`cs-pill ${selectedMarker?.date === m.date && selectedMarker?.pattern_id === m.pattern_id ? 'active' : ''}`}
                          onClick={() => setSelectedMarker(m)}
                        >
                          {m.date.slice(5)}: {m.pattern_name}
                        </button>
                      ))}
                    </div>
                  </div>
                </div>

                {/* Right: Selected Pattern Playbook + Active Today Signals */}
                <div style={{ display: 'flex', flexDirection: 'column', gap: '0.85rem' }}>
                  {selectedMarker ? (
                    <div className="cs-panel">
                      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: '0.75rem' }}>
                        <div>
                          <div style={{ fontSize: '0.72rem', color: '#fbbf24', fontWeight: 700, textTransform: 'uppercase' }}>
                            Selected Pattern ({selectedMarker.date})
                          </div>
                          <h3 style={{ margin: '2px 0 6px', fontSize: '1.12rem', color: '#f8fafc' }}>{selectedMarker.pattern_name}</h3>
                          <div style={{ display: 'flex', flexWrap: 'wrap', gap: '4px' }}>
                            <span className={`cs-badge ${typeBadgeClass(selectedMarker.type)}`}>{selectedMarker.type}</span>
                            <span className={`cs-badge ${relBadgeClass(selectedMarker.reliability)}`}>{selectedMarker.reliability} rel</span>
                            <span className="cs-badge cs-badge-neut">{selectedMarker.role}</span>
                            <span className="cs-badge cs-badge-neut">{selectedMarker.bar_quantity}B</span>
                          </div>
                        </div>
                        <CandleSchematicSvg
                          schematic={selectedMarker.schematic}
                          previousTrend={selectedMarker.previous_trend}
                          type={selectedMarker.type}
                          size="lg"
                        />
                      </div>

                      <p style={{ fontSize: '0.82rem', color: '#cbd5e1', margin: '0.7rem 0' }}>{selectedMarker.summary}</p>

                      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(2, 1fr)', gap: '0.5rem', marginBottom: '0.75rem' }}>
                        <div className="cs-panel" style={{ padding: '0.55rem 0.7rem' }}>
                          <div style={{ fontSize: '0.7rem', color: '#94a3b8' }}>CONVICTION & CLV</div>
                          <div style={{ fontSize: '1.05rem', fontWeight: 800, color: selectedMarker.conviction >= 75 ? '#34d399' : '#fbbf24' }}>
                            {selectedMarker.conviction} / 100 <span style={{ fontSize: '0.78rem', color: '#94a3b8' }}>({selectedMarker.clv_pct}% CLV)</span>
                          </div>
                        </div>
                        <div className="cs-panel" style={{ padding: '0.55rem 0.7rem' }}>
                          <div style={{ fontSize: '0.7rem', color: '#94a3b8' }}>2Y EMPIRICAL (N={selectedMarker.sample_n})</div>
                          <div style={{ fontSize: '0.92rem', fontWeight: 700, color: selectedMarker.win_rate_10d >= 55 ? '#34d399' : '#fbbf24' }}>
                            {selectedMarker.win_rate_10d}% WR · {selectedMarker.avg_ret_10d >= 0 ? '+' : ''}{selectedMarker.avg_ret_10d}% (10D)
                          </div>
                        </div>
                      </div>

                      <div style={{ fontSize: '0.78rem', marginBottom: '0.7rem' }}>
                        <strong style={{ color: '#e2e8f0' }}>Confluence Tags:</strong>
                        <div style={{ display: 'flex', flexWrap: 'wrap', gap: '4px', marginTop: '4px' }}>
                          {(selectedMarker.confluence_badges || []).length > 0 ? (
                            selectedMarker.confluence_badges.map((b, i) => <span key={i} className="cs-badge cs-badge-conf">{b}</span>)
                          ) : (
                            <span style={{ color: '#64748b' }}>Standalone candle signal (no nearby SMA/VP anchor)</span>
                          )}
                        </div>
                      </div>

                      <div className="cs-panel" style={{ padding: '0.65rem 0.75rem', background: 'rgba(15,23,42,0.85)' }}>
                        <div style={{ fontSize: '0.72rem', fontWeight: 700, color: '#38bdf8', marginBottom: '4px' }}>
                          <Target size={13} style={{ verticalAlign: 'middle' }} /> ACTIONABLE EXECUTION LEVELS
                        </div>
                        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(3, 1fr)', gap: '0.5rem', fontFamily: 'monospace', fontSize: '0.82rem' }}>
                          <div>Trigger<br /><b>${selectedMarker.trigger_price}</b></div>
                          <div>Invalidation<br /><b style={{ color: '#f87171' }}>${selectedMarker.stop_price} (-{selectedMarker.risk_pct}%)</b></div>
                          <div>2R Target<br /><b style={{ color: '#34d399' }}>${selectedMarker.target_2r}</b></div>
                        </div>
                      </div>
                    </div>
                  ) : (
                    <div className="cs-panel" style={{ color: '#94a3b8' }}>No candlestick signals fired in the last 60 sessions.</div>
                  )}

                  {activeStock.active_patterns?.length > 1 && (
                    <div className="cs-panel">
                      <strong style={{ fontSize: '0.82rem', display: 'block', marginBottom: '0.45rem' }}>
                        All Patterns Firing Today ({activeStock.active_patterns.length})
                      </strong>
                      <div style={{ display: 'flex', flexWrap: 'wrap', gap: '5px' }}>
                        {activeStock.active_patterns.map((p, i) => (
                          <button
                            key={i}
                            className={`cs-pill ${selectedMarker?.pattern_id === p.pattern_id && selectedMarker?.date === p.date ? 'active' : ''}`}
                            onClick={() => setSelectedMarker(p)}
                          >
                            {p.pattern_name} ({p.conviction})
                          </button>
                        ))}
                      </div>
                    </div>
                  )}
                </div>
              </div>
            )}
          </div>
        </div>
      )}

      {/* CANDLESTICK MASTER GUIDE MODAL */}
      {showInfoGuide && (
        <div className="cs-modal-backdrop" onClick={() => setShowInfoGuide(false)}>
          <div className="cs-modal" style={{ maxWidth: '880px' }} onClick={(e) => e.stopPropagation()}>
            <div className="cs-modal-header">
              <div>
                <h2 style={{ margin: 0, display: 'flex', alignItems: 'center', gap: '0.55rem' }}>
                  <ShieldCheck size={22} color="#38bdf8" /> Candlestick Pattern Engine Master Guide
                </h2>
                <div style={{ fontSize: '0.8rem', color: '#94a3b8', marginTop: '3px' }}>
                  90-pattern Huntraders taxonomy fused with institutional location confluence & empirical lakehouse calibration
                </div>
              </div>
              <button className="cs-btn" onClick={() => setShowInfoGuide(false)}><X size={16} /></button>
            </div>

            <div className="cs-pill-row" style={{ marginBottom: '1rem' }}>
              {[
                ['taxonomy', '1. 6-Axis Taxonomy'],
                ['confluence', '2. Confluence & Scoring'],
                ['empirical', '3. Empirical Backtest'],
                ['playbook', '4. Execution Rules'],
              ].map(([k, lbl]) => (
                <button key={k} className={`cs-pill ${guideTab === k ? 'active' : ''}`} onClick={() => setGuideTab(k)}>
                  {lbl}
                </button>
              ))}
            </div>

            <div className="cs-panel" style={{ fontSize: '0.88rem', lineHeight: 1.6, color: '#cbd5e1' }}>
              {guideTab === 'taxonomy' && (
                <div>
                  <h4 style={{ marginTop: 0, color: '#fbbf24' }}>Huntraders 6-Axis Classification (90 Patterns)</h4>
                  <ul style={{ paddingLeft: '1.2rem' }}>
                    <li><b>Type:</b> Bullish (37), Bearish (34), Neutral (19) — classifies expected directional edge or equilibrium pause.</li>
                    <li><b>Reliability:</b> High (23 classic high-conviction formations like Morning Star, Engulfing, Kicking, Abandoned Baby, Three White Soldiers), Medium (30), and Low (37).</li>
                    <li><b>Role:</b> Reversal (turning points after directional swings), Continuation (pause-and-go trends like Three Methods / Tasuki Gap / Mat Hold), or Neutral.</li>
                    <li><b>Candle Count (1B–5B):</b> Single-bar rejection candles through 5-bar multi-session structures (Rising/Falling Three Methods, Breakaway, Mat Hold, Ladder Bottom).</li>
                    <li><b>Previous Trend Gate:</b> Reversal patterns strictly require the matching incoming swing context (e.g., Bullish Hammer only fires after a pullback/downtrend, never at parabolic highs).</li>
                  </ul>
                </div>
              )}
              {guideTab === 'confluence' && (
                <div>
                  <h4 style={{ marginTop: 0, color: '#34d399' }}>Institutional Conviction Score (0–100)</h4>
                  <ul style={{ paddingLeft: '1.2rem' }}>
                    <li><b>Reliability Base (20–44 pts):</b> High reliability formations start at 44; Medium at 32; Low at 20.</li>
                    <li><b>Volume / VSA Alignment (-6 to +18 pts):</b> Expansion reversals & continuations reward institutional RVOL (≥ 1.25x–1.60x) and penalize light-volume fakeouts (&lt; 0.75x). Contraction patterns (Harami, Doji, Homing Pigeon) reward dry-up RVOL ≤ 0.85x. Use <b>6. Daily Avg Volume (20D)</b> to enforce ≥ 500K / 1M / 2M / 5M / 10M share liquidity.</li>
                    <li><b>Location Confluence (0–22 pts):</b> Up to +22 pts when the candle tests within 1.15 ATR / 2% of <b>SMA 20/50/200</b>, <b>63D Volume Profile VAH / POC / VAL</b>, or <b>20D Swing High/Low</b>.</li>
                    <li><b>Close Location Value (0–10 pts):</b> Bullish patterns closing in top 32% of bar range and bearish patterns closing in bottom 32% earn full execution bonus.</li>
                  </ul>
                </div>
              )}
              {guideTab === 'empirical' && (
                <div>
                  <h4 style={{ marginTop: 0, color: '#d8b4fe' }}>350-Stock Walk-Forward Empirical Calibration</h4>
                  <p>
                    Textbook candlestick reliability does not always match modern equity market microstructure. Clicking <b>Re-Calibrate</b> runs all 90 detectors over <b>2 years of daily bars across the top 350 liquid U.S. equities</b> and measures forward 5-day and 10-day directional returns, win rate, and Profit Factor.
                  </p>
                  <p style={{ marginBottom: 0 }}>
                    Toggle <b>Mode: Textbook ⇄ Empirical 10D</b> inside the filter bar to filter patterns strictly by proven historical Profit Factor & Win Rate on our lakehouse.
                  </p>
                </div>
              )}
              {guideTab === 'playbook' && (
                <div>
                  <h4 style={{ marginTop: 0, color: '#38bdf8' }}>Trade Trigger & Risk Management</h4>
                  <ul style={{ paddingLeft: '1.2rem', marginBottom: 0 }}>
                    <li><b>Bullish Trigger:</b> Buy only on confirmation above the pattern high (avoid guessing before supply clears). Place hard stop 0.25 ATR below the pattern low.</li>
                    <li><b>Bearish Trigger:</b> Short/hedge break below the pattern low with stop 0.25 ATR above pattern high.</li>
                    <li><b>Best Edge Filter:</b> Combine <code>High Conviction ≥ 75</code> + <code>At Key Level</code> + <code>Empirical WR ≥ 55%</code>, then inspect 30m TPO / Footprint absorption before sizing in.</li>
                  </ul>
                </div>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
