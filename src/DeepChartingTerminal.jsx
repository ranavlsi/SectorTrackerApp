import React, { useState, useEffect, useRef } from 'react';
import { createPortal } from 'react-dom';
import {
  Activity,
  BarChart2,
  Search,
  Shield,
  Target,
  Zap,
  TrendingUp,
  TrendingDown,
  Layers,
  CheckCircle2,
  XCircle,
  Radio,
  Loader,
  PanelRightClose,
  PanelRightOpen,
  Sparkles,
  Maximize2,
  Minimize2,
} from 'lucide-react';
import UnifiedPlotlyChart from './UnifiedPlotlyChart';
import { RossHaberPersonalityPanel } from './StockPersonalityBadge';

const QUICK_TICKERS = ['SPY', 'QQQ', 'NVDA', 'TSLA', 'AAPL', 'MSFT', 'META', 'PLTR', 'AMD', 'AVGO', 'HOOD', 'SMH'];

export default function DeepChartingTerminal({
  expertTickerData,
  isSearching,
  searchError,
  onSelectTicker,
  dnaData,
  loadingDna,
  onFetchDna,
  deepChartHandoff = null,
  onClearDeepChartHandoff,
}) {
  const [localInput, setLocalInput] = useState('');
  const [chartData, setChartData] = useState(null);
  const [dockTab, setDockTab] = useState('quant_ma'); // 'quant_ma', 'options_gex', 'dna_personality', 'fund_news'
  const [showRightDock, setShowRightDock] = useState(true);
  const [chartViewMode, setChartViewMode] = useState('quant_4pane'); // 'quant_4pane' | 'full_price' | 'tradingview_full'
  const [isFullChartScreen, setIsFullChartScreen] = useState(false);

  // PBPE 2.0 (Pivot Breakout Probability Engine) Live State
  const [pbpeData, setPbpeData] = useState(null);
  const [pbpeLoading, setPbpeLoading] = useState(false);
  const [pbpeTf, setPbpeTf] = useState('1D');
  const [pbpePivotType, setPbpePivotType] = useState('RESISTANCE');
  const [pbpePivotMode, setPbpePivotMode] = useState('auto');
  const [pbpePivotInput, setPbpePivotInput] = useState('');
  const [pbpeBacktest, setPbpeBacktest] = useState(null);
  const pendingCustomPivotRef = useRef('');
  const [dnaYears, setDnaYears] = useState(10);
  const [showSrZones, setShowSrZones] = useState(() => {
    try {
      const saved = localStorage.getItem('st_deepchart_sr_zones');
      return saved === null ? true : saved === 'true';
    } catch {
      return true;
    }
  });

  const handleToggleSrZones = (nextVal) => {
    setShowSrZones((prev) => {
      const val = typeof nextVal === 'boolean' ? nextVal : !prev;
      try {
        localStorage.setItem('st_deepchart_sr_zones', String(val));
      } catch {}
      return val;
    });
  };

  const activeTicker = expertTickerData?.ticker || chartData?.ticker || 'NVDA';

  const fetchPbpe = async (sym, tfVal = pbpeTf, ptypeVal = pbpePivotType, customPivot = '', pMode = pbpePivotMode) => {
    if (!sym) return;
    setPbpeLoading(true);
    try {
      const qs = new URLSearchParams({
        ticker: sym,
        tf: tfVal,
        pivot_type: ptypeVal,
        pivot_mode: pMode,
        mtf: 'true',
        live_gex: 'true',
      });
      if (customPivot && Number(customPivot) > 0) {
        qs.set('pivot', String(Number(customPivot)));
      }
      const res = await fetch(`/api/pbpe?${qs.toString()}`);
      if (res.ok) {
        const json = await res.json();
        setPbpeData(json);
      }
    } catch (err) {
      console.warn('PBPE fetch error:', err);
    } finally {
      setPbpeLoading(false);
    }
  };

  const handleInspectSrInPbpe = (zone) => {
    if (!zone || !zone.price) return;
    const targetPrice = String(zone.price);
    const targetRole = zone.role === 'SUPPORT' ? 'SUPPORT' : 'RESISTANCE';
    setShowRightDock(true);
    setPbpePivotInput(targetPrice);
    setDockTab('pbpe_breakout');
    if (pbpePivotType !== targetRole) {
      pendingCustomPivotRef.current = targetPrice;
      setPbpePivotType(targetRole);
    } else {
      fetchPbpe(activeTicker, pbpeTf, targetRole, targetPrice, pbpePivotMode);
    }
  };

  useEffect(() => {
    pendingCustomPivotRef.current = '';
    setPbpePivotInput('');
  }, [activeTicker]);

  useEffect(() => {
    if (activeTicker) {
      const customOverride = pendingCustomPivotRef.current;
      pendingCustomPivotRef.current = '';
      fetchPbpe(activeTicker, pbpeTf, pbpePivotType, customOverride, pbpePivotMode);
    }
  }, [activeTicker, pbpeTf, pbpePivotType, pbpePivotMode]);

  useEffect(() => {
    fetch('/api/pbpe/backtest')
      .then((r) => (r.ok ? r.json() : fetch('/pbpe_backtest_proof.json').then((rf) => (rf.ok ? rf.json() : null))))
      .then((d) => {
        if (d && d.headline) setPbpeBacktest(d);
      })
      .catch(() => {});
  }, []);

  // Auto-load default ticker (NVDA) if user opens Deep Charting tab directly without selecting a stock first
  useEffect(() => {
    if (!expertTickerData && !isSearching && typeof onSelectTicker === 'function') {
      onSelectTicker('NVDA');
    }
    const t = setTimeout(() => window.dispatchEvent(new Event('resize')), 120);
    return () => clearTimeout(t);
  }, []);

  // Auto-fetch 5-10 Year Historical DNA when user switches to DNA tab, ticker, or lookback window
  useEffect(() => {
    if (dockTab === 'dna_personality' && activeTicker && typeof onFetchDna === 'function') {
      if (
        !dnaData ||
        dnaData.ticker !== activeTicker ||
        dnaData.history_window?.requested_years !== dnaYears
      ) {
        onFetchDna(activeTicker, dnaYears, false);
      }
    }
  }, [dockTab, activeTicker, dnaYears]);

  const handleTickerSubmit = (e) => {
    e.preventDefault();
    const sym = localInput.trim().toUpperCase();
    if (!sym) return;
    if (typeof onSelectTicker === 'function') {
      onSelectTicker(sym);
    }
    setLocalInput('');
  };

  const sm = chartData?.summary_metrics || {};
  const maRibbon = chartData?.ma_ribbon || {};
  const maRibbonList = Array.isArray(chartData?.ma_ribbon_list) && chartData.ma_ribbon_list.length > 0
    ? chartData.ma_ribbon_list
    : ['ema9', 'ema21', 'sma50', 'sma150', 'sma200'].map((k) => maRibbon[k]).filter(Boolean);
  const td = chartData?.trend_diagnostics || null;
  const trendTemplate = chartData?.trend_template || { checks: [], passed: 0, total: 8 };
  const vp = chartData?.volume_profile || {};
  const opt = chartData?.options_intel || null;
  const tp = chartData?.trade_plan || expertTickerData?.trade_plan || null;

  const spotPrice = sm.last_price || expertTickerData?.trade_plan?.entry || 0;
  const chg1d = sm.change_1d_pct ?? expertTickerData?.technicals?.perf ?? 0;
  const stageText = td?.stage_label || expertTickerData?.technicals?.stage || 'Stage Analysis';
  const stageColor =
    td?.stage_color ||
    (stageText.includes('Stage 2')
      ? '#10b981'
      : stageText.includes('Stage 4')
      ? '#ef4444'
      : '#f59e0b');
  const masterScore = tp?.confluence_score ?? expertTickerData?.score ?? null;
  const scoreColor =
    masterScore >= 70 ? '#10b981' : masterScore >= 45 ? '#f59e0b' : '#ef4444';

  const tvEmbedUrl = `https://s.tradingview.com/widgetembed/?symbol=${encodeURIComponent(activeTicker)}&interval=D&hidesidetoolbar=0&symboledit=1&saveimage=1&toolbarbg=0b101b&studies=MASimple%40tv-basicstudies%1FMAExp%40tv-basicstudies%1FRSI%40tv-basicstudies&theme=dark&style=1&timezone=America%2FNew_York&withdateranges=1&locale=en`;

  return (
    <div
      style={{
        width: '100%',
        minHeight: 'calc(100vh - 105px)',
        display: 'flex',
        flexDirection: 'column',
        gap: '0.45rem',
        color: '#f8fafc',
      }}
    >
      {/* ===================================================================== */}
      {/* 1. COMPACT INSTITUTIONAL COMMAND HEADER & INSTANT TICKER SWITCHER     */}
      {/* ===================================================================== */}
      <div
        style={{
          background: 'linear-gradient(135deg, rgba(15, 23, 42, 0.95), rgba(9, 13, 22, 0.98))',
          border: '1px solid rgba(56, 189, 248, 0.25)',
          borderRadius: '10px',
          padding: '0.48rem 0.75rem',
          display: 'flex',
          flexDirection: 'column',
          gap: '0.35rem',
          boxShadow: '0 6px 18px rgba(0, 0, 0, 0.32)',
        }}
      >
        <div
          style={{
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'center',
            flexWrap: 'wrap',
            gap: '0.5rem',
          }}
        >
          {/* Left: Ticker Identity, Spot Price, Stage & Key Vital Badges */}
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.45rem', flexWrap: 'wrap', minWidth: 0 }}>
            <div style={{ display: 'flex', alignItems: 'baseline', gap: '0.4rem', minWidth: 0 }}>
              <span
                style={{
                  fontSize: '1.45rem',
                  fontWeight: 900,
                  color: '#ffffff',
                  fontFamily: 'monospace',
                  letterSpacing: '0.02em',
                }}
              >
                {activeTicker}
              </span>
              {expertTickerData?.name && (
                <span
                  title={expertTickerData.name}
                  style={{
                    fontSize: '0.76rem',
                    color: '#94a3b8',
                    fontWeight: 500,
                    maxWidth: '190px',
                    overflow: 'hidden',
                    textOverflow: 'ellipsis',
                    whiteSpace: 'nowrap',
                  }}
                >
                  {expertTickerData.name}
                </span>
              )}
            </div>

            {spotPrice > 0 && (
              <div style={{ display: 'flex', alignItems: 'baseline', gap: '0.35rem', fontFamily: 'monospace' }}>
                <span style={{ fontSize: '1.22rem', fontWeight: 800, color: '#f8fafc' }}>
                  ${spotPrice.toFixed(2)}
                </span>
                <span
                  style={{
                    fontSize: '0.75rem',
                    fontWeight: 800,
                    padding: '1px 6px',
                    borderRadius: '4px',
                    background: chg1d >= 0 ? 'rgba(16, 185, 129, 0.16)' : 'rgba(239, 68, 68, 0.16)',
                    border: `1px solid ${chg1d >= 0 ? 'rgba(16, 185, 129, 0.45)' : 'rgba(239, 68, 68, 0.45)'}`,
                    color: chg1d >= 0 ? '#10b981' : '#f87171',
                  }}
                >
                  {chg1d >= 0 ? '+' : ''}
                  {chg1d.toFixed(2)}%
                </span>
              </div>
            )}

            {/* Compact Sub-Stage Pill */}
            <span
              style={{
                padding: '2px 7px',
                borderRadius: '5px',
                background: `${stageColor}1f`,
                border: `1px solid ${stageColor}77`,
                color: stageColor,
                fontSize: '0.7rem',
                fontWeight: 800,
                fontFamily: 'monospace',
              }}
              title={td?.narrative || stageText}
            >
              🏛️ {td?.stage_code || stageText}
            </span>

            {td?.verdict_short && (
              <span
                style={{
                  padding: '2px 7px',
                  borderRadius: '5px',
                  background: `${td.verdict_color || '#f59e0b'}1f`,
                  border: `1px solid ${td.verdict_color || '#f59e0b'}77`,
                  color: td.verdict_color || '#f59e0b',
                  fontSize: '0.69rem',
                  fontWeight: 800,
                  fontFamily: 'monospace',
                }}
                title={`${td.verdict} — ${td.tactical_zone}`}
              >
                {td.verdict_short}
              </span>
            )}

            <span
              style={{
                padding: '2px 7px',
                borderRadius: '5px',
                background: trendTemplate.passed >= 6 ? 'rgba(16,185,129,0.14)' : trendTemplate.passed >= 4 ? 'rgba(245,158,11,0.14)' : 'rgba(239,68,68,0.14)',
                border: `1px solid ${trendTemplate.passed >= 6 ? 'rgba(16,185,129,0.45)' : trendTemplate.passed >= 4 ? 'rgba(245,158,11,0.45)' : 'rgba(239,68,68,0.45)'}`,
                color: trendTemplate.passed >= 6 ? '#10b981' : trendTemplate.passed >= 4 ? '#fbbf24' : '#f87171',
                fontSize: '0.69rem',
                fontWeight: 700,
                fontFamily: 'monospace',
              }}
              title="Mark Minervini 8-Point Stage 2 Trend Template Score"
            >
              TT: {trendTemplate.passed}/8
            </span>

            {masterScore !== null && (
              <span
                style={{
                  padding: '2px 7px',
                  borderRadius: '5px',
                  background: `${scoreColor}1a`,
                  border: `1px solid ${scoreColor}66`,
                  color: scoreColor,
                  fontSize: '0.7rem',
                  fontWeight: 800,
                  fontFamily: 'monospace',
                }}
                title={tp?.active_setup || 'Walk-Forward Quantitative Confluence Score'}
              >
                ⚡ Score: {masterScore}/100 ({tp?.grade || 'B'})
              </span>
            )}

            {pbpeData && !pbpeData.error && (() => {
              const pProb = Number(pbpeData.total_probability || 0);
              const pReg = pbpeData.regime_classification || 'NEUTRAL_CONSOLIDATION';
              const pCol = pReg === 'ABSORPTION_SQUEEZE' ? '#10b981' : pReg === 'DISTRIBUTION_TRAP' ? '#f43f5e' : '#f59e0b';
              const pShort = pReg === 'ABSORPTION_SQUEEZE' ? 'SQUEEZE' : pReg === 'DISTRIBUTION_TRAP' ? 'TRAP' : 'NEUTRAL';
              return (
                <button
                  type="button"
                  data-testid="dc-pbpe-header-badge"
                  onClick={() => { setShowRightDock(true); setDockTab('pbpe_breakout'); }}
                  title={`Pivot Breakout Probability Engine: ${pProb}% (${pReg}) at $${pbpeData.pivot_price} — Click to open PBPE Scorecard`}
                  style={{
                    padding: '2px 7px',
                    borderRadius: '5px',
                    background: `${pCol}1d`,
                    border: `1px solid ${pCol}88`,
                    color: pCol,
                    fontSize: '0.7rem',
                    fontWeight: 800,
                    fontFamily: 'monospace',
                    cursor: 'pointer',
                  }}
                >
                  🎯 PBPE {Math.round(pProb)}% · {pShort}
                </button>
              );
            })()}

            {sm.adr_20_pct !== undefined && (
              <span
                style={{
                  fontSize: '0.69rem', fontFamily: 'monospace', color: '#cbd5e1',
                  background: 'rgba(255,255,255,0.04)', padding: '2px 6px', borderRadius: '4px',
                  border: '1px solid rgba(148,163,184,0.16)',
                }}
              >
                20D ADR:<strong style={{ color: '#38bdf8' }}>{sm.adr_20_pct}%</strong> · ATR:<strong style={{ color: '#f59e0b' }}>${sm.atr_14}</strong>
              </span>
            )}

            {(sm.ud_vol_ratio_50d ?? sm.ud_vol_ratio_20d) !== undefined && (
              <span
                style={{
                  fontSize: '0.69rem', fontFamily: 'monospace', color: '#cbd5e1',
                  background: 'rgba(255,255,255,0.04)', padding: '2px 6px', borderRadius: '4px',
                  border: '1px solid rgba(148,163,184,0.16)',
                }}
              >
                50D U/D:{' '}
                <strong style={{ color: (sm.ud_vol_ratio_50d ?? sm.ud_vol_ratio_20d) >= 1.2 ? '#10b981' : '#f87171' }}>
                  {sm.ud_vol_ratio_50d ?? sm.ud_vol_ratio_20d}x
                </strong>
              </span>
            )}
          </div>

          {/* Right: Chart Mode Switcher + Ticker Input + Full Chart + Dock Toggle */}
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.4rem', flexWrap: 'wrap' }}>
            <div
              style={{
                display: 'flex', alignItems: 'center', gap: '2px', background: 'rgba(2, 6, 23, 0.8)',
                border: '1px solid rgba(148, 163, 184, 0.2)', borderRadius: '6px', padding: '2px',
              }}
            >
              {[
                { id: 'quant_4pane', label: '📊 4-Pane Quant' },
                { id: 'full_price', label: '📈 Full Price' },
                { id: 'tradingview_full', label: '🏛️ TradingView Full Chart' },
              ].map((m) => {
                const isAct = chartViewMode === m.id;
                return (
                  <button
                    key={m.id}
                    type="button"
                    onClick={() => {
                      setChartViewMode(m.id);
                      if (m.id === 'full_price' || m.id === 'tradingview_full') {
                        setShowRightDock(false);
                      } else {
                        setShowRightDock(true);
                      }
                    }}
                    style={{
                      padding: '3px 7px',
                      borderRadius: '4px',
                      border: isAct ? '1px solid rgba(56, 189, 248, 0.5)' : '1px solid transparent',
                      background: isAct ? 'rgba(56, 189, 248, 0.2)' : 'transparent',
                      color: isAct ? '#38bdf8' : '#94a3b8',
                      fontSize: '0.68rem',
                      fontFamily: 'monospace',
                      fontWeight: isAct ? 800 : 600,
                      cursor: 'pointer',
                    }}
                  >
                    {m.label}
                  </button>
                );
              })}
            </div>

            <form onSubmit={handleTickerSubmit} style={{ display: 'flex', alignItems: 'center', gap: '4px' }}>
              <div
                style={{
                  display: 'flex', alignItems: 'center', background: 'rgba(2, 6, 23, 0.75)',
                  border: '1px solid rgba(56, 189, 248, 0.35)', borderRadius: '6px', padding: '2px 7px',
                }}
              >
                <Search size={12} color="#38bdf8" style={{ marginRight: '4px', flexShrink: 0 }} />
                <input
                  type="text"
                  value={localInput}
                  onChange={(e) => setLocalInput(e.target.value)}
                  placeholder="Ticker (e.g. NVDA)..."
                  style={{
                    background: 'transparent', border: 'none', outline: 'none',
                    color: '#f8fafc', fontFamily: 'monospace', fontSize: '0.73rem', width: '148px',
                  }}
                />
              </div>
              <button
                type="submit"
                style={{
                  padding: '3px 9px', borderRadius: '5px', border: '1px solid #38bdf8',
                  background: 'rgba(56, 189, 248, 0.2)', color: '#38bdf8',
                  fontSize: '0.71rem', fontWeight: 800, cursor: 'pointer',
                }}
              >
                Plot
              </button>
            </form>

            <button
              type="button"
              onClick={() => {
                setIsFullChartScreen((f) => {
                  const next = !f;
                  if (next) setShowRightDock(false);
                  return next;
                });
              }}
              style={{
                padding: '3px 9px', borderRadius: '5px', border: '1px solid rgba(16, 185, 129, 0.45)',
                background: isFullChartScreen ? 'rgba(239, 68, 68, 0.2)' : 'rgba(16, 185, 129, 0.16)',
                color: isFullChartScreen ? '#f87171' : '#10b981',
                fontSize: '0.7rem', fontFamily: 'monospace', fontWeight: 800,
                cursor: 'pointer', display: 'flex', alignItems: 'center', gap: '4px',
              }}
              title="Expand Active Chart to Fullscreen (100vw × 100vh)"
            >
              {isFullChartScreen ? <Minimize2 size={12} /> : <Maximize2 size={12} />}
              {isFullChartScreen ? 'Exit Full' : 'Full Chart'}
            </button>

            <button
              type="button"
              onClick={() => setShowRightDock((d) => !d)}
              style={{
                padding: '3px 8px', borderRadius: '5px', border: '1px solid rgba(148, 163, 184, 0.25)',
                background: 'rgba(15, 23, 42, 0.8)', color: '#cbd5e1',
                fontSize: '0.7rem', fontWeight: 600, cursor: 'pointer', display: 'flex', alignItems: 'center', gap: '4px',
              }}
            >
              {showRightDock ? <PanelRightClose size={13} /> : <PanelRightOpen size={13} />}
              {showRightDock ? 'Hide Dock' : 'Quant Dock'}
            </button>
          </div>
        </div>

        {/* Row 2: Quick Switch + 52W Range + Footprint Counters */}
        <div
          style={{
            display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap',
            gap: '0.35rem', paddingTop: '0.28rem', borderTop: '1px solid rgba(148, 163, 184, 0.12)',
          }}
        >
          <div style={{ display: 'flex', alignItems: 'center', gap: '3px', flexWrap: 'wrap' }}>
            <span style={{ fontSize: '0.65rem', color: '#64748b', fontWeight: 700, marginRight: '3px' }}>QUICK:</span>
            {QUICK_TICKERS.map((sym) => {
              const isCurr = sym === activeTicker;
              return (
                <button
                  key={sym}
                  type="button"
                  onClick={() => onSelectTicker && onSelectTicker(sym)}
                  style={{
                    padding: '1px 6px', borderRadius: '4px',
                    border: isCurr ? '1px solid #38bdf8' : '1px solid rgba(148, 163, 184, 0.16)',
                    background: isCurr ? 'rgba(56, 189, 248, 0.22)' : 'rgba(2, 6, 23, 0.45)',
                    color: isCurr ? '#38bdf8' : '#cbd5e1',
                    fontSize: '0.68rem', fontFamily: 'monospace', fontWeight: isCurr ? 800 : 600, cursor: 'pointer',
                  }}
                >
                  {sym}
                </button>
              );
            })}
          </div>

          {sm.high_52w > 0 && (
            <div style={{ display: 'flex', alignItems: 'center', gap: '0.55rem', fontSize: '0.69rem', fontFamily: 'monospace', color: '#94a3b8' }}>
              <span>
                52W: <strong style={{ color: '#ef4444' }}>${sm.low_52w}</strong>–<strong style={{ color: '#10b981' }}>${sm.high_52w}</strong>{' '}
                (<span style={{ color: sm.pct_off_52w_high >= -10 ? '#10b981' : '#f59e0b' }}>{sm.pct_off_52w_high}%</span>)
              </span>
              <span style={{ color: '#00f2fe' }}>⚡{sm.pocket_pivot_count || 0} PP</span>
              <span style={{ color: '#fbbf24' }}>💧{sm.vdu_count || 0} VDU</span>
              <span style={{ color: '#38bdf8' }}>🔵{sm.blue_dot_count || 0} RS</span>
            </div>
          )}
        </div>

        {/* Row 3: Compact SMA Stretch + MarketSurge Buy Point Status */}
        {(maRibbonList.length > 0 || chartData?.marketsurge?.buy_point > 0) && (
          <div
            style={{
              display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap',
              gap: '0.35rem', paddingTop: '0.28rem', borderTop: '1px solid rgba(148, 163, 184, 0.12)',
              fontFamily: 'monospace', fontSize: '0.67rem',
            }}
          >
            <div style={{ display: 'flex', alignItems: 'center', gap: '4px', flexWrap: 'wrap' }}>
              <span style={{ color: '#64748b', fontWeight: 800 }}>SMA EXT:</span>
              {maRibbonList.map((m) => {
                if (m.dist_pct === null || m.dist_pct === undefined) return null;
                const stColor = m.state_color || '#94a3b8';
                return (
                  <span
                    key={m.label}
                    style={{
                      display: 'inline-flex', alignItems: 'center', gap: '4px',
                      padding: '1px 5px', borderRadius: '4px',
                      background: 'rgba(2, 6, 23, 0.65)', border: `1px solid ${stColor}55`,
                    }}
                    title={`${m.label} ($${m.value}): ${m.dist_pct >= 0 ? '+' : ''}${m.dist_pct}% (${m.atr_multiple >= 0 ? '+' : ''}${m.atr_multiple}x ATR | ${m.pct_rank_ordinal || `${m.pct_rank_1y}%`} 1Y %ile) — ${m.stretch_state}`}
                  >
                    <strong style={{ color: m.color }}>{m.label}:</strong>
                    <span style={{ color: m.dist_pct >= 0 ? '#10b981' : '#f87171', fontWeight: 700 }}>
                      {m.dist_pct >= 0 ? '+' : ''}{m.dist_pct}%
                    </span>
                    <span style={{ color: stColor, fontSize: '0.61rem', fontWeight: 800 }}>{m.stretch_state}</span>
                  </span>
                );
              })}
            </div>

            {chartData?.marketsurge?.buy_point > 0 && (() => {
              const ms = chartData.marketsurge;
              const distPct = ms.distance_to_pivot_pct ?? ms.dist_to_pivot_pct ?? 0;
              const pColor = ms.pivot_status_color || ms.status_color || '#10b981';
              return (
                <div style={{ display: 'flex', alignItems: 'center', gap: '6px', flexWrap: 'wrap' }}>
                  <span style={{ color: '#c084fc', fontWeight: 800 }}>🏆 {ms.pattern_name}</span>
                  <span style={{ color: '#94a3b8' }}>
                    {ms.is_actionable_buy_point === false ? 'Reclaim' : 'Buy Pt'}:{' '}
                    <strong style={{ color: ms.is_actionable_buy_point === false ? '#f59e0b' : '#10b981' }}>
                      ${ms.buy_point.toFixed(2)}
                    </strong>{' '}
                    ({distPct >= 0 ? '+' : ''}{distPct}%)
                  </span>
                  <span
                    style={{
                      padding: '1px 6px', borderRadius: '4px', background: `${pColor}22`,
                      border: `1px solid ${pColor}66`, color: pColor, fontWeight: 800,
                    }}
                  >
                    {ms.pivot_badge || ms.pivot_status}
                  </span>
                </div>
              );
            })()}
          </div>
        )}
      </div>

      {/* ===================================================================== */}
      {/* 2. MAIN PRO TERMINAL WORKSPACE: 4-PANE CHART + QUANT TELEMETRY DOCK   */}
      {/* ===================================================================== */}
      <div
        style={{
          flex: 1,
          width: '100%',
          display: 'grid',
          gridTemplateColumns: showRightDock ? 'minmax(0, 1fr) clamp(310px, 25vw, 355px)' : 'minmax(0, 1fr)',
          gap: '0.65rem',
          alignItems: 'stretch',
        }}
      >
        {/* LEFT: Interactive Institutional Chart (TradingView iframe when selected; UnifiedPlotlyChart stays mounted to preserve state) */}
        <div style={{ minHeight: '690px', width: '100%', minWidth: 0, display: 'flex', flexDirection: 'column', position: 'relative' }}>
          {chartViewMode === 'tradingview_full' && (() => {
            const tvNode = (
              <div
                style={{
                  position: isFullChartScreen ? 'fixed' : 'relative',
                  inset: isFullChartScreen ? 0 : 'auto',
                  width: isFullChartScreen ? '100vw' : '100%',
                  height: isFullChartScreen ? '100vh' : '730px',
                  zIndex: isFullChartScreen ? 999999 : 2,
                  background: '#070b12',
                  border: '1px solid rgba(56, 189, 248, 0.25)',
                  borderRadius: isFullChartScreen ? 0 : '10px',
                  display: 'flex',
                  flexDirection: 'column',
                  overflow: 'hidden',
                }}
              >
                <div
                  style={{
                    display: 'flex', justifyContent: 'space-between', alignItems: 'center',
                    padding: '0.45rem 0.85rem', background: 'rgba(15, 23, 42, 0.96)',
                    borderBottom: '1px solid rgba(148, 163, 184, 0.16)', flexWrap: 'wrap', gap: '0.5rem',
                  }}
                >
                  <div style={{ display: 'flex', alignItems: 'center', gap: '0.6rem', flexWrap: 'wrap' }}>
                    <span style={{ fontSize: '0.78rem', fontWeight: 800, color: '#38bdf8', fontFamily: 'monospace' }}>
                      🏛️ TRADINGVIEW FULL INTERACTIVE CHART · {activeTicker}
                    </span>
                    <span style={{ fontSize: '0.7rem', color: '#94a3b8' }}>
                      (Drawing Tools, Fibonacci &amp; Multi-Timeframe Studies)
                    </span>
                  </div>
                  <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
                    <button
                      type="button"
                      onClick={() => {
                        setChartViewMode('quant_4pane');
                        setShowRightDock(true);
                      }}
                      style={{
                        padding: '3px 9px', borderRadius: '5px', border: '1px solid rgba(56, 189, 248, 0.4)',
                        background: 'rgba(56, 189, 248, 0.15)', color: '#38bdf8',
                        fontSize: '0.7rem', fontFamily: 'monospace', fontWeight: 700, cursor: 'pointer',
                      }}
                    >
                      📊 Back to 4-Pane Quant + GEX
                    </button>
                    <button
                      type="button"
                      onClick={() => setIsFullChartScreen((f) => !f)}
                      style={{
                        padding: '3px 9px', borderRadius: '5px', border: '1px solid rgba(16, 185, 129, 0.45)',
                        background: isFullChartScreen ? 'rgba(239, 68, 68, 0.2)' : 'rgba(16, 185, 129, 0.16)',
                        color: isFullChartScreen ? '#f87171' : '#10b981',
                        fontSize: '0.7rem', fontFamily: 'monospace', fontWeight: 800, cursor: 'pointer',
                        display: 'flex', alignItems: 'center', gap: '4px',
                      }}
                    >
                      {isFullChartScreen ? <Minimize2 size={13} /> : <Maximize2 size={13} />}
                      {isFullChartScreen ? 'Exit Fullscreen' : 'Fullscreen'}
                    </button>
                  </div>
                </div>
                <iframe
                  key={`tv_${activeTicker}`}
                  title={`TradingView ${activeTicker}`}
                  src={tvEmbedUrl}
                  style={{
                    flex: 1,
                    width: '100%',
                    height: isFullChartScreen ? 'calc(100vh - 45px)' : '685px',
                    border: 'none',
                    background: '#070b12',
                  }}
                  allowFullScreen
                />
              </div>
            );
            return isFullChartScreen && typeof document !== 'undefined'
              ? createPortal(tvNode, document.body)
              : tvNode;
          })()}

          <div
            style={{
              display: chartViewMode === 'tradingview_full' ? 'none' : 'flex',
              flexDirection: 'column',
              flex: 1,
              width: '100%',
              minWidth: 0,
            }}
          >
            <UnifiedPlotlyChart
              ticker={activeTicker}
              pbpeData={pbpeData}
              externalSrZones={showSrZones}
              onToggleSrZones={handleToggleSrZones}
              onChartDataLoaded={setChartData}
              onSelectTicker={onSelectTicker}
              externalPaneLayout={chartViewMode === 'full_price' ? 'full_price' : '4pane'}
              onPaneLayoutChange={(mode) => {
                setChartViewMode(mode === 'full_price' ? 'full_price' : 'quant_4pane');
                if (mode === 'full_price') setShowRightDock(false);
              }}
              externalFullscreen={isFullChartScreen}
              onToggleFullscreen={(nextFs) => {
                setIsFullChartScreen(nextFs);
                if (nextFs) setShowRightDock(false);
              }}
              deepChartHandoff={deepChartHandoff}
              onClearDeepChartHandoff={onClearDeepChartHandoff}
            />
          </div>
        </div>

        {/* RIGHT: High-Density Institutional Quant Telemetry Dock */}
        {showRightDock && (
          <div
            style={{
              background: 'rgba(11, 16, 27, 0.95)',
              border: '1px solid rgba(148, 163, 184, 0.16)',
              borderRadius: '10px',
              display: 'flex',
              flexDirection: 'column',
              maxHeight: '780px',
              overflow: 'hidden',
            }}
          >
            {/* Dock Sub-Navigation Tabs */}
            <div
              style={{
                display: 'grid',
                gridTemplateColumns: 'repeat(5, 1fr)',
                gap: '2px',
                padding: '4px',
                background: 'rgba(2, 6, 23, 0.85)',
                borderBottom: '1px solid rgba(148, 163, 184, 0.14)',
              }}
            >
              {[
                { id: 'quant_ma', label: '🧭 Quant' },
                { id: 'pbpe_breakout', label: '🎯 PBPE' },
                { id: 'options_gex', label: '🛡️ GEX/IV' },
                { id: 'dna_personality', label: '🧬 10Y DNA' },
                { id: 'fund_news', label: '🏛️ Fund' },
              ].map((tb) => {
                const active = dockTab === tb.id;
                return (
                  <button
                    key={tb.id}
                    type="button"
                    onClick={() => setDockTab(tb.id)}
                    style={{
                      padding: '6px 4px',
                      borderRadius: '6px',
                      border: active ? '1px solid rgba(56, 189, 248, 0.45)' : '1px solid transparent',
                      background: active ? 'rgba(56, 189, 248, 0.16)' : 'transparent',
                      color: active ? '#38bdf8' : '#94a3b8',
                      fontSize: '0.7rem',
                      fontWeight: active ? 800 : 600,
                      cursor: 'pointer',
                      textAlign: 'center',
                    }}
                  >
                    {tb.label}
                  </button>
                );
              })}
            </div>

            {/* Dock Scrollable Body */}
            <div
              style={{
                flex: 1,
                overflowY: 'auto',
                overflowX: 'hidden',
                padding: '0.55rem',
                display: 'flex',
                flexDirection: 'column',
                gap: '0.6rem',
              }}
            >
              {/* =============================================================== */}
              {/* DOCK TAB 1: QUANT & MOVING AVERAGE MATRIX + TRADE PLAN          */}
              {/* =============================================================== */}
              {dockTab === 'quant_ma' && (
                <>
                  {/* 0. Stage, Trend Lifecycle & Where We Are In Trend Card */}
                  {td && (
                    <div
                      style={{
                        background: 'linear-gradient(145deg, rgba(15, 23, 42, 0.85), rgba(9, 13, 22, 0.95))',
                        border: `1px solid ${(td.stage_color || '#38bdf8')}55`,
                        borderRadius: '8px',
                        padding: '0.7rem',
                        display: 'flex',
                        flexDirection: 'column',
                        gap: '0.55rem',
                      }}
                    >
                      <div
                        style={{
                          display: 'flex',
                          justifyContent: 'space-between',
                          alignItems: 'center',
                          gap: '0.4rem',
                        }}
                      >
                        <span
                          style={{
                            fontSize: '0.73rem',
                            fontWeight: 800,
                            color: '#38bdf8',
                            textTransform: 'uppercase',
                            letterSpacing: '0.04em',
                          }}
                        >
                          🧭 Where We Are in Trend &amp; Stage
                        </span>
                        <span
                          style={{
                            padding: '2px 7px',
                            borderRadius: '4px',
                            background: `${td.stage_color || '#10b981'}22`,
                            border: `1px solid ${td.stage_color || '#10b981'}66`,
                            color: td.stage_color || '#10b981',
                            fontSize: '0.68rem',
                            fontWeight: 800,
                            fontFamily: 'monospace',
                          }}
                        >
                          {td.stage_code}
                        </span>
                      </div>

                      {/* 6-Stage Visual Lifecycle Progress Bar */}
                      <div
                        style={{
                          display: 'grid',
                          gridTemplateColumns: 'repeat(6, 1fr)',
                          gap: '3px',
                        }}
                      >
                        {(td.lifecycle_steps || []).map((st) => {
                          const isHere = st.step === td.stage_index;
                          const stepColor =
                            st.step === 1
                              ? '#38bdf8'
                              : st.step === 2
                              ? '#00f2fe'
                              : st.step === 3
                              ? '#10b981'
                              : st.step === 4
                              ? '#f59e0b'
                              : st.step === 5
                              ? '#fb923c'
                              : '#ef4444';
                          return (
                            <div
                              key={st.step}
                              style={{
                                padding: '4px 2px',
                                borderRadius: '5px',
                                textAlign: 'center',
                                background: isHere ? `${stepColor}28` : 'rgba(2, 6, 23, 0.6)',
                                border: isHere
                                  ? `1.5px solid ${stepColor}`
                                  : '1px solid rgba(148, 163, 184, 0.14)',
                                boxShadow: isHere ? `0 0 10px ${stepColor}40` : 'none',
                              }}
                            >
                              <div
                                style={{
                                  fontSize: '0.6rem',
                                  fontWeight: 800,
                                  fontFamily: 'monospace',
                                  color: isHere ? stepColor : '#64748b',
                                }}
                              >
                                {isHere ? `📍 ${st.code}` : st.code}
                              </div>
                              <div
                                style={{
                                  fontSize: '0.58rem',
                                  color: isHere ? '#f8fafc' : '#475569',
                                  fontWeight: isHere ? 700 : 500,
                                }}
                              >
                                {st.label}
                              </div>
                            </div>
                          );
                        })}
                      </div>

                      {/* Stage, Regime & Run Maturity Telemetry Grid */}
                      <div
                        style={{
                          display: 'grid',
                          gridTemplateColumns: '1fr',
                          gap: '0.35rem',
                          fontFamily: 'monospace',
                          fontSize: '0.7rem',
                        }}
                      >
                        <div
                          style={{
                            background: 'rgba(2, 6, 23, 0.6)',
                            padding: '5px 8px',
                            borderRadius: '6px',
                            borderLeft: `3px solid ${td.stage_color || '#10b981'}`,
                          }}
                        >
                          <div style={{ fontSize: '0.62rem', color: '#94a3b8' }}>WEINSTEIN / MINERVINI STAGE</div>
                          <div style={{ fontWeight: 800, color: td.stage_color || '#f8fafc', fontSize: '0.73rem' }}>
                            {td.stage_label}
                          </div>
                        </div>

                        <div
                          style={{
                            background: 'rgba(2, 6, 23, 0.6)',
                            padding: '5px 8px',
                            borderRadius: '6px',
                            borderLeft: `3px solid ${td.regime_color || '#38bdf8'}`,
                          }}
                        >
                          <div style={{ fontSize: '0.62rem', color: '#94a3b8' }}>TREND STRUCTURE &amp; MA ALIGNMENT</div>
                          <div style={{ fontWeight: 700, color: '#e2e8f0', fontSize: '0.71rem' }}>
                            {td.trend_regime}
                          </div>
                        </div>

                        <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '0.35rem' }}>
                          <div
                            style={{
                              background: 'rgba(2, 6, 23, 0.6)',
                              padding: '5px 8px',
                              borderRadius: '6px',
                            }}
                          >
                            <div style={{ fontSize: '0.61rem', color: '#94a3b8' }}>POSITION IN TREND LEG</div>
                            <div style={{ fontWeight: 800, color: '#38bdf8', fontSize: '0.7rem', marginTop: '2px' }}>
                              {td.maturity_phase}
                            </div>
                          </div>

                          <div
                            style={{
                              background: 'rgba(2, 6, 23, 0.6)',
                              padding: '5px 8px',
                              borderRadius: '6px',
                            }}
                          >
                            <div style={{ fontSize: '0.61rem', color: '#94a3b8' }}>STRETCH THERMOMETER</div>
                            <div
                              style={{
                                fontWeight: 800,
                                color: td.verdict_color || '#f59e0b',
                                fontSize: '0.72rem',
                                marginTop: '2px',
                              }}
                            >
                              {td.stretch_index}/100 · {td.verdict_short}
                            </div>
                          </div>
                        </div>
                      </div>

                      {/* Tactical Action Zone & Narrative */}
                      <div
                        style={{
                          background: `${td.verdict_color || '#38bdf8'}14`,
                          border: `1px solid ${td.verdict_color || '#38bdf8'}44`,
                          borderRadius: '6px',
                          padding: '6px 8px',
                          fontSize: '0.69rem',
                          lineHeight: 1.4,
                          color: '#e2e8f0',
                        }}
                      >
                        <div style={{ fontWeight: 800, color: td.verdict_color || '#38bdf8', marginBottom: '2px' }}>
                          {td.verdict}
                        </div>
                        <div style={{ color: '#cbd5e1', fontSize: '0.67rem' }}>{td.narrative}</div>
                      </div>
                    </div>
                  )}

                  {/* 1. Moving Average Overextension & Stretch Matrix */}
                  <div
                    style={{
                      background: 'rgba(15, 23, 42, 0.65)',
                      border: '1px solid rgba(148, 163, 184, 0.14)',
                      borderRadius: '8px',
                      padding: '0.65rem',
                    }}
                  >
                    <div
                      style={{
                        fontSize: '0.73rem',
                        fontWeight: 800,
                        color: '#38bdf8',
                        textTransform: 'uppercase',
                        letterSpacing: '0.04em',
                        marginBottom: '0.45rem',
                        display: 'flex',
                        justifyContent: 'space-between',
                      }}
                    >
                      <span>📈 SMA Overextension &amp; Stretch Matrix</span>
                      <span style={{ color: '#94a3b8', fontSize: '0.67rem' }}>Spot ${spotPrice.toFixed(2)}</span>
                    </div>
                    <table style={{ width: '100%', borderCollapse: 'collapse', fontFamily: 'monospace', fontSize: '0.63rem' }}>
                      <thead>
                        <tr style={{ color: '#64748b', borderBottom: '1px solid rgba(148,163,184,0.12)', textAlign: 'left' }}>
                          <th style={{ padding: '4px 3px 4px 0', whiteSpace: 'nowrap' }}>MA</th>
                          <th style={{ padding: '4px 4px', whiteSpace: 'nowrap' }}>Level</th>
                          <th style={{ padding: '4px 4px', whiteSpace: 'nowrap' }}>% / ATR</th>
                          <th style={{ padding: '4px 3px', whiteSpace: 'nowrap' }}>%ile</th>
                          <th style={{ padding: '4px 0 4px 3px', textAlign: 'right', whiteSpace: 'nowrap' }}>State</th>
                        </tr>
                      </thead>
                      <tbody>
                        {maRibbonList.map((m) => {
                          const stColor = m.state_color || (m.above ? '#10b981' : '#f87171');
                          const shortStateMap = {
                            'AT SUPPORT / TIGHT': 'TIGHT SUPP',
                            'BELOW RESISTANCE': 'BELOW RES',
                            'OVEREXTENDED': 'OVEREXT',
                            'OVERSOLD STRETCH': 'OVERSOLD',
                            'NORMAL TREND': 'NORMAL',
                            'PULLBACK / BELOW': 'PULLBACK',
                            'BROKEN / WEAK': 'WEAK',
                          };
                          const shortState = shortStateMap[m.stretch_state] || m.stretch_state || (m.above ? 'ABOVE' : 'BELOW');
                          return (
                            <tr key={m.label} style={{ borderBottom: '1px solid rgba(148,163,184,0.06)' }}>
                              <td style={{ padding: '4px 3px 4px 0', fontWeight: 800, color: m.color, whiteSpace: 'nowrap' }}>
                                {m.label}
                                <span
                                  style={{
                                    marginLeft: '2px',
                                    fontSize: '0.6rem',
                                    color: m.slope === 'Rising' ? '#10b981' : m.slope === 'Falling' ? '#f87171' : '#94a3b8',
                                  }}
                                  title={`Slope: ${m.slope}`}
                                >
                                  {m.slope === 'Rising' ? '↗' : m.slope === 'Falling' ? '↘' : '→'}
                                </span>
                              </td>
                              <td style={{ padding: '4px 4px', color: '#e2e8f0', whiteSpace: 'nowrap' }}>
                                {m.value ? `$${m.value.toFixed(2)}` : '—'}
                              </td>
                              <td
                                style={{
                                  padding: '4px 4px',
                                  fontWeight: 700,
                                  color: m.dist_pct >= 0 ? '#10b981' : '#f87171',
                                  whiteSpace: 'nowrap',
                                }}
                              >
                                {m.dist_pct !== null ? `${m.dist_pct >= 0 ? '+' : ''}${m.dist_pct}%` : '—'}
                                {m.atr_multiple !== undefined && m.atr_multiple !== null && (
                                  <div style={{ fontSize: '0.58rem', color: '#94a3b8', fontWeight: 600 }}>
                                    {m.atr_multiple >= 0 ? '+' : ''}
                                    {m.atr_multiple}x
                                  </div>
                                )}
                              </td>
                              <td style={{ padding: '4px 3px', color: '#cbd5e1', fontSize: '0.62rem', whiteSpace: 'nowrap' }}>
                                {m.pct_rank_1y !== undefined && m.pct_rank_1y !== null ? `${m.pct_rank_1y}%` : '—'}
                              </td>
                              <td style={{ padding: '4px 0 4px 3px', textAlign: 'right' }}>
                                <span
                                  title={m.stretch_state || ''}
                                  style={{
                                    padding: '2px 4px',
                                    borderRadius: '4px',
                                    fontSize: '0.58rem',
                                    fontWeight: 800,
                                    background: `${stColor}22`,
                                    border: `1px solid ${stColor}55`,
                                    color: stColor,
                                    whiteSpace: 'nowrap',
                                  }}
                                >
                                  {shortState}
                                </span>
                              </td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>

                  {/* 1.5 MarketSurge Official Pattern & Buy Point Card */}
                  {chartData?.marketsurge?.buy_point > 0 && (() => {
                    const ms = chartData.marketsurge;
                    const isAct = ms.is_actionable_buy_point !== false;
                    const distPct = ms.distance_to_pivot_pct ?? ms.dist_to_pivot_pct ?? 0;
                    const pColor = ms.pivot_status_color || ms.status_color || '#10b981';
                    return (
                      <div
                        style={{
                          background: 'linear-gradient(145deg, rgba(88, 28, 135, 0.16), rgba(9, 13, 22, 0.92))',
                          border: '1px solid rgba(192, 132, 252, 0.45)',
                          borderRadius: '8px',
                          padding: '0.65rem',
                        }}
                      >
                        <div
                          style={{
                            fontSize: '0.72rem', fontWeight: 800, color: '#c084fc', textTransform: 'uppercase',
                            marginBottom: '0.4rem', display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '6px',
                          }}
                        >
                          <span>🏆 {isAct ? 'MarketSurge Buy Pt' : 'Base Repair Watch'}</span>
                          <span
                            style={{
                              fontFamily: 'monospace', fontSize: '0.62rem', padding: '2px 6px', borderRadius: '4px',
                              background: `${pColor}22`, border: `1px solid ${pColor}66`, color: pColor,
                            }}
                          >
                            {ms.pivot_badge || 'PIVOT'} ({distPct >= 0 ? '+' : ''}{distPct}%)
                          </span>
                        </div>
                        <div
                          style={{
                            fontSize: '0.72rem', fontWeight: 800, color: '#f8fafc', marginBottom: '0.4rem',
                            fontFamily: 'monospace', display: 'flex', justifyContent: 'space-between',
                          }}
                        >
                          <span>{ms.pattern_name}</span>
                          <span style={{ color: '#fbbf24', fontSize: '0.65rem' }}>
                            -{ms.base_depth_pct}% Depth · {ms.base_length_weeks}w
                          </span>
                        </div>
                        <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '0.4rem', fontFamily: 'monospace' }}>
                          <div style={{ background: 'rgba(2,6,23,0.6)', padding: '6px 8px', borderRadius: '6px', borderLeft: `3px solid ${isAct ? '#10b981' : '#f59e0b'}` }}>
                            <div style={{ fontSize: '0.61rem', color: '#94a3b8' }}>{isAct ? 'Official Buy Point' : '21/50 Reclaim Pivot'}</div>
                            <div style={{ fontSize: '0.9rem', fontWeight: 900, color: isAct ? '#10b981' : '#f59e0b' }}>
                              ${ms.buy_point.toFixed(2)}
                            </div>
                          </div>
                          <div style={{ background: 'rgba(2,6,23,0.6)', padding: '6px 8px', borderRadius: '6px', borderLeft: '3px solid #34d399' }}>
                            <div style={{ fontSize: '0.61rem', color: '#94a3b8' }}>5% Pivot Zone</div>
                            <div style={{ fontSize: '0.76rem', fontWeight: 800, color: '#34d399', marginTop: '2px' }}>
                              ${ms.buy_point.toFixed(2)} – ${ms.buy_zone_high.toFixed(2)}
                            </div>
                          </div>
                          <div style={{ background: 'rgba(2,6,23,0.6)', padding: '6px 8px', borderRadius: '6px', borderLeft: '3px solid #ef4444' }}>
                            <div style={{ fontSize: '0.61rem', color: '#94a3b8' }}>{isAct ? '-7.5% Pivot Stop' : '-7.5% Spot Risk'}</div>
                            <div style={{ fontSize: '0.84rem', fontWeight: 800, color: '#ef4444' }}>
                              ${ms.stop_loss.toFixed(2)}
                            </div>
                          </div>
                          <div style={{ background: 'rgba(2,6,23,0.6)', padding: '6px 8px', borderRadius: '6px', borderLeft: '3px solid #38bdf8' }}>
                            <div style={{ fontSize: '0.61rem', color: '#94a3b8' }}>+20–25% Extension</div>
                            <div style={{ fontSize: '0.75rem', fontWeight: 800, color: '#38bdf8', marginTop: '2px' }}>
                              ${ms.profit_goal_20.toFixed(2)} – ${ms.profit_goal_25.toFixed(2)}
                            </div>
                          </div>
                        </div>
                      </div>
                    );
                  })()}

                  {/* 2. Walk-Forward Validated & Direction-Aware Trade Plan Card */}
                  {tp && (
                    <div
                      style={{
                        background: tp.direction === 'DEFENSIVE' ? 'rgba(245, 158, 11, 0.06)' : 'rgba(16, 185, 129, 0.06)',
                        border: `1px solid ${tp.direction === 'DEFENSIVE' ? 'rgba(245, 158, 11, 0.35)' : 'rgba(16, 185, 129, 0.32)'}`,
                        borderRadius: '8px',
                        padding: '0.65rem',
                      }}
                    >
                      <div
                        style={{
                          fontSize: '0.72rem', fontWeight: 800,
                          color: tp.direction === 'DEFENSIVE' ? '#f59e0b' : '#10b981',
                          textTransform: 'uppercase', marginBottom: '0.35rem',
                          display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '4px',
                        }}
                      >
                        <span>🎯 {tp.direction === 'DEFENSIVE' ? 'Capital Preservation Plan' : 'Walk-Forward Trade Plan'}</span>
                        <span style={{ fontFamily: 'monospace', fontSize: '0.66rem', color: '#38bdf8' }}>
                          {tp.grade || 'B'} ({tp.confluence_score ?? 50}/100)
                        </span>
                      </div>
                      <div style={{ fontSize: '0.68rem', fontFamily: 'monospace', color: '#cbd5e1', marginBottom: '0.45rem' }}>
                        {tp.status_label} · <span style={{ color: '#94a3b8' }}>{tp.active_setup}</span>
                      </div>
                      {tp.direction === 'DEFENSIVE' ? (
                        <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '0.4rem', fontFamily: 'monospace' }}>
                          <div style={{ background: 'rgba(2,6,23,0.55)', padding: '6px 8px', borderRadius: '6px' }}>
                            <div style={{ fontSize: '0.62rem', color: '#94a3b8' }}>Current Spot (Hold Cash)</div>
                            <div style={{ fontSize: '0.88rem', fontWeight: 800, color: '#f8fafc' }}>${tp.entry?.toFixed(2)}</div>
                          </div>
                          <div style={{ background: 'rgba(2,6,23,0.55)', padding: '6px 8px', borderRadius: '6px' }}>
                            <div style={{ fontSize: '0.62rem', color: '#94a3b8' }}>Support Floor (-2 ATR)</div>
                            <div style={{ fontSize: '0.88rem', fontWeight: 800, color: '#ef4444' }}>
                              ${tp.stop_loss?.toFixed(2)} (-{tp.risk_pct}%)
                            </div>
                          </div>
                          <div style={{ background: 'rgba(2,6,23,0.55)', padding: '6px 8px', borderRadius: '6px' }}>
                            <div style={{ fontSize: '0.62rem', color: '#94a3b8' }}>21-EMA Overhead Res</div>
                            <div style={{ fontSize: '0.88rem', fontWeight: 800, color: '#fb923c' }}>${tp.target_1?.toFixed(2)}</div>
                          </div>
                          <div style={{ background: 'rgba(2,6,23,0.55)', padding: '6px 8px', borderRadius: '6px' }}>
                            <div style={{ fontSize: '0.62rem', color: '#94a3b8' }}>Bull Reclaim Trigger</div>
                            <div style={{ fontSize: '0.88rem', fontWeight: 800, color: '#f59e0b' }}>${tp.profit_target?.toFixed(2)}</div>
                          </div>
                        </div>
                      ) : (
                        <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '0.4rem', fontFamily: 'monospace' }}>
                          <div style={{ background: 'rgba(2,6,23,0.55)', padding: '6px 8px', borderRadius: '6px' }}>
                            <div style={{ fontSize: '0.62rem', color: '#94a3b8' }}>{tp.direction === 'WAIT_PULLBACK' ? '21-EMA Pullback Entry' : 'Pivot / Spot Entry'}</div>
                            <div style={{ fontSize: '0.88rem', fontWeight: 800, color: '#ffffff' }}>${tp.entry?.toFixed(2)}</div>
                          </div>
                          <div style={{ background: 'rgba(2,6,23,0.55)', padding: '6px 8px', borderRadius: '6px' }}>
                            <div style={{ fontSize: '0.62rem', color: '#94a3b8' }}>Stop Loss (-2.0 ATR)</div>
                            <div style={{ fontSize: '0.88rem', fontWeight: 800, color: '#ef4444' }}>
                              ${tp.stop_loss?.toFixed(2)} (-{tp.risk_pct}%)
                            </div>
                          </div>
                          <div style={{ background: 'rgba(2,6,23,0.55)', padding: '6px 8px', borderRadius: '6px' }}>
                            <div style={{ fontSize: '0.62rem', color: '#94a3b8' }}>Scale 50% (+2 ATR→BE)</div>
                            <div style={{ fontSize: '0.88rem', fontWeight: 800, color: '#38bdf8' }}>${(tp.target_1 || tp.entry * 1.04)?.toFixed(2)}</div>
                          </div>
                          <div style={{ background: 'rgba(2,6,23,0.55)', padding: '6px 8px', borderRadius: '6px' }}>
                            <div style={{ fontSize: '0.62rem', color: '#94a3b8' }}>Runner T2 (+3.5 ATR)</div>
                            <div style={{ fontSize: '0.88rem', fontWeight: 800, color: '#10b981' }}>
                              ${tp.profit_target?.toFixed(2)} (+{tp.reward_pct}%)
                            </div>
                          </div>
                        </div>
                      )}
                      {tp.backtest_evidence && (
                        <div style={{ marginTop: '0.4rem', fontSize: '0.61rem', color: '#64748b', fontFamily: 'monospace' }}>
                          ✓ OOS Walk-Forward (25 Leaders): {tp.backtest_evidence.oos_win_rate_pct}% Win · PF {tp.backtest_evidence.oos_profit_factor} · Avg +{tp.backtest_evidence.oos_avg_return_pct}%
                        </div>
                      )}
                    </div>
                  )}

                  {/* 2.5 Support & Resistance Ladder (Click any level to score in PBPE 2.0) */}
                  {chartData?.sr_zones && ((chartData.sr_zones.resistances?.length || 0) > 0 || (chartData.sr_zones.supports?.length || 0) > 0) && (() => {
                    const sr = chartData.sr_zones;
                    const resRows = [...(sr.resistances || [])].reverse();
                    const supRows = sr.supports || [];
                    const renderSrRow = (z) => {
                      const isRes = z.role === 'RESISTANCE';
                      const accent = isRes ? '#fb7185' : '#34d399';
                      const bg = isRes ? 'rgba(244, 63, 94, 0.08)' : 'rgba(16, 185, 129, 0.08)';
                      const border = isRes ? 'rgba(244, 63, 94, 0.25)' : 'rgba(16, 185, 129, 0.25)';
                      return (
                        <button
                          key={`${z.role}-${z.label}-${z.price}`}
                          type="button"
                          data-testid={`sr-row-${z.label}`}
                          title="Click to score this level in PBPE 2.0"
                          onClick={() => handleInspectSrInPbpe(z)}
                          style={{
                            width: '100%',
                            display: 'flex',
                            justifyContent: 'space-between',
                            alignItems: 'center',
                            gap: '6px',
                            padding: '5px 7px',
                            borderRadius: '6px',
                            border: `1px solid ${border}`,
                            background: bg,
                            cursor: 'pointer',
                            textAlign: 'left',
                            fontFamily: 'monospace',
                          }}
                        >
                          <div style={{ display: 'flex', alignItems: 'center', gap: '6px', minWidth: 0 }}>
                            <span
                              style={{
                                fontSize: '0.64rem',
                                fontWeight: 800,
                                color: accent,
                                background: isRes ? 'rgba(244, 63, 94, 0.16)' : 'rgba(16, 185, 129, 0.16)',
                                padding: '1px 5px',
                                borderRadius: '4px',
                                minWidth: '24px',
                                textAlign: 'center',
                              }}
                            >
                              {z.label}
                            </span>
                            <div style={{ display: 'flex', flexDirection: 'column', minWidth: 0 }}>
                              <span style={{ fontSize: '0.75rem', fontWeight: 800, color: '#f8fafc' }}>
                                ${Number(z.price).toFixed(2)}{' '}
                                <span style={{ fontSize: '0.62rem', fontWeight: 600, color: accent }}>
                                  ({z.dist_pct >= 0 ? '+' : ''}{z.dist_pct}%)
                                </span>
                              </span>
                              <span style={{ fontSize: '0.59rem', color: '#94a3b8' }}>
                                ${Number(z.zone_low).toFixed(2)}–${Number(z.zone_high).toFixed(2)}
                              </span>
                            </div>
                          </div>
                          <div style={{ display: 'flex', alignItems: 'center', gap: '4px', flexWrap: 'wrap', justifyContent: 'flex-end' }}>
                            {z.is_polarity_flip && (
                              <span style={{ fontSize: '0.58rem', padding: '1px 4px', borderRadius: '3px', background: 'rgba(251, 191, 36, 0.16)', color: '#fbbf24', fontWeight: 800 }}>
                                🔄 Flip
                              </span>
                            )}
                            {z.hvn_confluence && (
                              <span style={{ fontSize: '0.58rem', padding: '1px 4px', borderRadius: '3px', background: 'rgba(56, 189, 248, 0.16)', color: '#38bdf8', fontWeight: 800 }}>
                                HVN
                              </span>
                            )}
                            <span style={{ fontSize: '0.62rem', color: '#cbd5e1', fontWeight: 700 }}>
                              {z.touches}x
                            </span>
                            <span
                              style={{
                                fontSize: '0.59rem',
                                fontWeight: 800,
                                padding: '1px 5px',
                                borderRadius: '4px',
                                background: z.tier === 'MAJOR' ? 'rgba(245, 158, 11, 0.18)' : 'rgba(148, 163, 184, 0.14)',
                                color: z.tier === 'MAJOR' ? '#fbbf24' : '#cbd5e1',
                              }}
                            >
                              {z.tier} · {z.strength}
                            </span>
                          </div>
                        </button>
                      );
                    };
                    return (
                      <div
                        data-testid="sr-ladder-card"
                        style={{
                          background: 'rgba(15, 23, 42, 0.65)',
                          border: '1px solid rgba(56, 189, 248, 0.22)',
                          borderRadius: '8px',
                          padding: '0.65rem',
                        }}
                      >
                        <div
                          style={{
                            fontSize: '0.74rem',
                            fontWeight: 800,
                            color: '#38bdf8',
                            textTransform: 'uppercase',
                            letterSpacing: '0.04em',
                            marginBottom: '0.45rem',
                            display: 'flex',
                            justifyContent: 'space-between',
                            alignItems: 'center',
                            gap: '6px',
                          }}
                        >
                          <span>🧱 Support &amp; Resistance Ladder</span>
                          <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
                            <span style={{ fontSize: '0.64rem', fontFamily: 'monospace', color: '#94a3b8' }}>
                              {sr.risk_reward_to_r1 != null ? `R:R ${sr.risk_reward_to_r1}x · ` : ''}
                              {(sr.resistances || []).length}R · {(sr.supports || []).length}S
                            </span>
                            <button
                              type="button"
                              data-testid="sr-ladder-toggle-btn"
                              aria-pressed={showSrZones}
                              title="Toggle Support & Resistance zones on/off on chart"
                              onClick={() => handleToggleSrZones()}
                              style={{
                                padding: '1px 7px',
                                fontSize: '0.62rem',
                                fontWeight: 800,
                                fontFamily: 'monospace',
                                borderRadius: '4px',
                                border: showSrZones ? '1px solid rgba(16, 185, 129, 0.55)' : '1px solid rgba(148, 163, 184, 0.25)',
                                background: showSrZones ? 'rgba(16, 185, 129, 0.16)' : 'rgba(2, 6, 23, 0.65)',
                                color: showSrZones ? '#34d399' : '#64748b',
                                cursor: 'pointer',
                              }}
                            >
                              {showSrZones ? 'ON' : 'OFF'}
                            </button>
                          </div>
                        </div>
                        <div style={{ display: 'flex', flexDirection: 'column', gap: '4px' }}>
                          {resRows.map(renderSrRow)}
                          <div
                            style={{
                              display: 'flex',
                              justifyContent: 'space-between',
                              alignItems: 'center',
                              padding: '3px 8px',
                              margin: '2px 0',
                              borderRadius: '5px',
                              background: 'rgba(56, 189, 248, 0.12)',
                              border: '1px dashed rgba(56, 189, 248, 0.45)',
                              fontFamily: 'monospace',
                              fontSize: '0.67rem',
                              fontWeight: 800,
                              color: '#38bdf8',
                            }}
                          >
                            <span>SPOT ${Number(sr.spot).toFixed(2)}</span>
                            <span style={{ color: '#94a3b8', fontWeight: 600 }}>Click level → PBPE 2.0</span>
                          </div>
                          {supRows.map(renderSrRow)}
                        </div>
                      </div>
                    );
                  })()}

                  {/* 3. Volume Profile & Institutional Order Flow Levels */}
                  <div
                    style={{
                      background: 'rgba(15, 23, 42, 0.65)',
                      border: '1px solid rgba(148, 163, 184, 0.14)',
                      borderRadius: '8px',
                      padding: '0.65rem',
                    }}
                  >
                    <div
                      style={{
                        fontSize: '0.74rem',
                        fontWeight: 800,
                        color: '#a855f7',
                        textTransform: 'uppercase',
                        letterSpacing: '0.04em',
                        marginBottom: '0.45rem',
                      }}
                    >
                      📊 Volume-by-Price &amp; Value Area
                    </div>
                    <div style={{ display: 'grid', gridTemplateColumns: 'repeat(3, 1fr)', gap: '0.4rem', fontFamily: 'monospace' }}>
                      <div style={{ background: 'rgba(2,6,23,0.55)', padding: '6px', borderRadius: '6px', textAlign: 'center' }}>
                        <div style={{ fontSize: '0.64rem', color: '#94a3b8' }}>POC (HVN)</div>
                        <div style={{ fontSize: '0.86rem', fontWeight: 800, color: '#38bdf8' }}>
                          {vp.poc_price ? `$${vp.poc_price.toFixed(2)}` : '—'}
                        </div>
                      </div>
                      <div style={{ background: 'rgba(2,6,23,0.55)', padding: '6px', borderRadius: '6px', textAlign: 'center' }}>
                        <div style={{ fontSize: '0.64rem', color: '#94a3b8' }}>VAH (70% High)</div>
                        <div style={{ fontSize: '0.86rem', fontWeight: 800, color: '#818cf8' }}>
                          {vp.vah_price ? `$${vp.vah_price.toFixed(2)}` : '—'}
                        </div>
                      </div>
                      <div style={{ background: 'rgba(2,6,23,0.55)', padding: '6px', borderRadius: '6px', textAlign: 'center' }}>
                        <div style={{ fontSize: '0.64rem', color: '#94a3b8' }}>VAL (70% Low)</div>
                        <div style={{ fontSize: '0.86rem', fontWeight: 800, color: '#818cf8' }}>
                          {vp.val_price ? `$${vp.val_price.toFixed(2)}` : '—'}
                        </div>
                      </div>
                    </div>
                  </div>

                  {/* 4. Minervini 8-Point Stage 2 Trend Template Checklist */}
                  <div
                    style={{
                      background: 'rgba(15, 23, 42, 0.65)',
                      border: '1px solid rgba(148, 163, 184, 0.14)',
                      borderRadius: '8px',
                      padding: '0.65rem',
                    }}
                  >
                    <div
                      style={{
                        fontSize: '0.74rem',
                        fontWeight: 800,
                        color: '#f59e0b',
                        textTransform: 'uppercase',
                        letterSpacing: '0.04em',
                        marginBottom: '0.45rem',
                        display: 'flex',
                        justifyContent: 'space-between',
                      }}
                    >
                      <span>🏆 Minervini Trend Template</span>
                      <span style={{ fontFamily: 'monospace' }}>
                        {trendTemplate.passed}/{trendTemplate.total} Passed
                      </span>
                    </div>
                    <div style={{ display: 'flex', flexDirection: 'column', gap: '4px' }}>
                      {(trendTemplate.checks || []).map((chk, i) => (
                        <div
                          key={i}
                          style={{
                            display: 'flex',
                            justifyContent: 'space-between',
                            alignItems: 'center',
                            fontSize: '0.71rem',
                            padding: '3px 6px',
                            borderRadius: '4px',
                            background: chk.passed ? 'rgba(16,185,129,0.07)' : 'rgba(239,68,68,0.06)',
                          }}
                        >
                          <span style={{ color: chk.passed ? '#e2e8f0' : '#94a3b8' }}>{chk.rule}</span>
                          <span
                            style={{
                              fontFamily: 'monospace',
                              fontWeight: 800,
                              color: chk.passed ? '#10b981' : '#ef4444',
                            }}
                          >
                            {chk.passed ? '✓ PASS' : '✗ FAIL'}
                          </span>
                        </div>
                      ))}
                    </div>
                  </div>
                </>
              )}

              {/* =============================================================== */}
              {/* DOCK TAB 2: REAL OPTIONS GEX WALLS & VOLATILITY SURFACE         */}
              {/* =============================================================== */}
              {dockTab === 'options_gex' && (
                <>
                  {opt ? (
                    <>
                      <div
                        style={{
                          background: 'rgba(15, 23, 42, 0.65)',
                          border: '1px solid rgba(168, 85, 247, 0.3)',
                          borderRadius: '8px',
                          padding: '0.65rem',
                        }}
                      >
                        <div
                          style={{
                            display: 'flex',
                            justifyContent: 'space-between',
                            alignItems: 'center',
                            marginBottom: '0.5rem',
                          }}
                        >
                          <span style={{ fontSize: '0.74rem', fontWeight: 800, color: '#c084fc' }}>
                            🛡️ DEALER GAMMA &amp; KEY WALLS
                          </span>
                          <span
                            style={{
                              fontSize: '0.66rem',
                              fontFamily: 'monospace',
                              fontWeight: 800,
                              padding: '2px 6px',
                              borderRadius: '4px',
                              background: `${opt.gamma_color || '#38bdf8'}22`,
                              color: opt.gamma_color || '#38bdf8',
                              border: `1px solid ${opt.gamma_color || '#38bdf8'}55`,
                            }}
                          >
                            {opt.gamma_badge || opt.gamma_regime}
                          </span>
                        </div>

                        <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '0.45rem', fontFamily: 'monospace' }}>
                          <div style={{ background: 'rgba(2,6,23,0.55)', padding: '6px 8px', borderRadius: '6px' }}>
                            <div style={{ fontSize: '0.64rem', color: '#94a3b8' }}>Call Wall (GEX Res)</div>
                            <div style={{ fontSize: '0.92rem', fontWeight: 800, color: '#10b981' }}>
                              ${opt.call_wall?.toFixed(2)}
                            </div>
                          </div>
                          <div style={{ background: 'rgba(2,6,23,0.55)', padding: '6px 8px', borderRadius: '6px' }}>
                            <div style={{ fontSize: '0.64rem', color: '#94a3b8' }}>Put Wall (GEX Sup)</div>
                            <div style={{ fontSize: '0.92rem', fontWeight: 800, color: '#ef4444' }}>
                              ${opt.put_wall?.toFixed(2)}
                            </div>
                          </div>
                          <div style={{ background: 'rgba(2,6,23,0.55)', padding: '6px 8px', borderRadius: '6px' }}>
                            <div style={{ fontSize: '0.64rem', color: '#94a3b8' }}>Zero Gamma Flip</div>
                            <div style={{ fontSize: '0.92rem', fontWeight: 800, color: '#f59e0b' }}>
                              ${opt.zero_gamma?.toFixed(2)}
                            </div>
                          </div>
                          <div style={{ background: 'rgba(2,6,23,0.55)', padding: '6px 8px', borderRadius: '6px' }}>
                            <div style={{ fontSize: '0.64rem', color: '#94a3b8' }}>Options Max Pain</div>
                            <div style={{ fontSize: '0.92rem', fontWeight: 800, color: '#a855f7' }}>
                              ${opt.max_pain?.toFixed(2)}
                            </div>
                          </div>
                        </div>

                        <div
                          style={{
                            marginTop: '0.5rem',
                            display: 'flex',
                            justifyContent: 'space-between',
                            fontSize: '0.72rem',
                            fontFamily: 'monospace',
                            color: '#cbd5e1',
                            paddingTop: '0.4rem',
                            borderTop: '1px solid rgba(148,163,184,0.12)',
                          }}
                        >
                          <span>
                            Net GEX:{' '}
                            <strong style={{ color: (opt.net_gex || 0) >= 0 ? '#10b981' : '#ef4444' }}>
                              {(opt.net_gex || 0) >= 0 ? '+' : ''}${opt.net_gex}M
                            </strong>
                          </span>
                          <span>
                            Call Flow: <strong style={{ color: '#10b981' }}>{opt.call_vol_pct}%</strong>
                          </span>
                          <span>
                            OI PCR: <strong style={{ color: '#38bdf8' }}>{opt.pcr_oi}</strong>
                          </span>
                        </div>
                      </div>

                      {/* Implied Volatility, 25Δ Skew & Expected Move */}
                      <div
                        style={{
                          background: 'rgba(15, 23, 42, 0.65)',
                          border: '1px solid rgba(148, 163, 184, 0.14)',
                          borderRadius: '8px',
                          padding: '0.65rem',
                        }}
                      >
                        <div style={{ fontSize: '0.74rem', fontWeight: 800, color: '#38bdf8', marginBottom: '0.45rem' }}>
                          ⚡ 30D ATM IV, 25Δ SKEW &amp; EXPECTED MOVE
                        </div>
                        <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '0.45rem', fontFamily: 'monospace' }}>
                          <div style={{ background: 'rgba(2,6,23,0.55)', padding: '6px 8px', borderRadius: '6px' }}>
                            <div style={{ fontSize: '0.64rem', color: '#94a3b8' }}>30D ATM IV (Rank)</div>
                            <div style={{ fontSize: '0.88rem', fontWeight: 800, color: '#c084fc' }}>
                              {opt.atm_iv_30d}% ({opt.iv_rank_30d}% Rank)
                            </div>
                          </div>
                          <div style={{ background: 'rgba(2,6,23,0.55)', padding: '6px 8px', borderRadius: '6px' }}>
                            <div style={{ fontSize: '0.64rem', color: '#94a3b8' }}>25Δ Put-Call Skew</div>
                            <div
                              style={{
                                fontSize: '0.88rem',
                                fontWeight: 800,
                                color: (opt.skew_25d || 0) > 3 ? '#f87171' : '#10b981',
                              }}
                            >
                              {opt.skew_25d > 0 ? '+' : ''}
                              {opt.skew_25d}% ({opt.skew_rank_30d}% Rk)
                            </div>
                          </div>
                          <div style={{ background: 'rgba(2,6,23,0.55)', padding: '6px 8px', borderRadius: '6px' }}>
                            <div style={{ fontSize: '0.64rem', color: '#94a3b8' }}>1-Day Implied Move</div>
                            <div style={{ fontSize: '0.88rem', fontWeight: 800, color: '#38bdf8' }}>
                              ±${opt.expected_move_1d}
                            </div>
                          </div>
                          <div style={{ background: 'rgba(2,6,23,0.55)', padding: '6px 8px', borderRadius: '6px' }}>
                            <div style={{ fontSize: '0.64rem', color: '#94a3b8' }}>5-Day Implied Move</div>
                            <div style={{ fontSize: '0.88rem', fontWeight: 800, color: '#f59e0b' }}>
                              ±${opt.expected_move_5d}
                            </div>
                          </div>
                        </div>
                      </div>

                      {/* AI Options Strategy Playbook */}
                      {opt.ai_recommendation && (() => {
                        const ai = opt.ai_recommendation;
                        const biasTxt = ai.bias || ai.directional_bias || 'TACTICAL';
                        const stratTxt = ai.strategy || ai.strategy_name || ai.title || 'Options Structure';
                        const summaryTxt = ai.microstructure_rationale || ai.executive_summary || '';
                        const biasCol = ai.bias_color || (String(biasTxt).includes('BEAR') ? '#ef4444' : String(biasTxt).includes('BULL') ? '#10b981' : '#38bdf8');
                        return (
                          <div
                            style={{
                              background: 'rgba(56, 189, 248, 0.06)',
                              border: '1px solid rgba(56, 189, 248, 0.28)',
                              borderRadius: '8px',
                              padding: '0.65rem',
                            }}
                          >
                            <div
                              style={{
                                display: 'flex',
                                justifyContent: 'space-between',
                                alignItems: 'center',
                                marginBottom: '0.35rem',
                                gap: '6px',
                              }}
                            >
                              <span style={{ fontSize: '0.73rem', fontWeight: 800, color: '#38bdf8' }}>
                                🤖 AI OPTIONS STRATEGY
                              </span>
                              <span
                                style={{
                                  fontSize: '0.65rem',
                                  fontFamily: 'monospace',
                                  fontWeight: 800,
                                  color: biasCol,
                                }}
                              >
                                {biasTxt} ({ai.conviction_score}/100)
                              </span>
                            </div>
                            <div style={{ fontSize: '0.78rem', fontWeight: 700, color: '#f8fafc', marginBottom: '3px' }}>
                              {stratTxt}
                            </div>
                            {ai.options_spec && (
                              <div style={{ fontSize: '0.69rem', fontFamily: 'monospace', color: '#c084fc', marginBottom: '4px' }}>
                                Spec: {ai.options_spec}
                              </div>
                            )}
                            {summaryTxt && (
                              <div style={{ fontSize: '0.71rem', color: '#cbd5e1', lineHeight: 1.45 }}>
                                {summaryTxt}
                              </div>
                            )}
                            {(ai.risk_reward || ai.stop_loss || ai.target_primary) && (
                              <div
                                style={{
                                  marginTop: '0.45rem', paddingTop: '0.35rem', borderTop: '1px solid rgba(148,163,184,0.14)',
                                  display: 'flex', justifyContent: 'space-between', fontFamily: 'monospace', fontSize: '0.67rem', color: '#94a3b8',
                                }}
                              >
                                {ai.stop_loss != null && <span>Stop: <strong style={{ color: '#ef4444' }}>${ai.stop_loss}</strong></span>}
                                {ai.target_primary != null && <span>Target: <strong style={{ color: '#10b981' }}>${ai.target_primary}</strong></span>}
                                {ai.risk_reward && <span>R:R <strong style={{ color: '#38bdf8' }}>{ai.risk_reward}</strong></span>}
                              </div>
                            )}
                          </div>
                        );
                      })()}
                    </>
                  ) : (
                    <div style={{ padding: '1.5rem', textAlign: 'center', color: '#94a3b8', fontSize: '0.8rem' }}>
                      No active options chain found in DuckDB lakehouse for {activeTicker}.
                    </div>
                  )}
                </>
              )}

              {/* =============================================================== */}
              {/* DOCK TAB 3: 5-10 YEAR STOCK PERSONALITY & HISTORICAL DNA        */}
              {/* =============================================================== */}
              {dockTab === 'dna_personality' && (
                <div data-testid="stock-personality-profiler" style={{ display: 'flex', flexDirection: 'column', gap: '0.55rem' }}>
                  {/* Profiler Header & 5Y / 10Y Lookback Controls */}
                  <div
                    style={{
                      background: 'rgba(15, 23, 42, 0.78)',
                      border: '1px solid rgba(236, 72, 153, 0.32)',
                      borderRadius: '8px',
                      padding: '0.55rem 0.65rem',
                      display: 'flex',
                      justifyContent: 'space-between',
                      alignItems: 'center',
                      gap: '6px',
                      flexWrap: 'wrap',
                    }}
                  >
                    <span style={{ fontSize: '0.73rem', fontWeight: 800, color: '#f472b6', letterSpacing: '0.03em' }}>
                      🧬 5–10Y STOCK PERSONALITY
                    </span>
                    <div style={{ display: 'flex', alignItems: 'center', gap: '4px' }}>
                      <button
                        type="button"
                        data-testid="dna-years-5y"
                        onClick={() => setDnaYears(5)}
                        style={{
                          padding: '2px 7px',
                          borderRadius: '4px',
                          fontSize: '0.64rem',
                          fontWeight: 800,
                          fontFamily: 'monospace',
                          border: dnaYears === 5 ? '1px solid #38bdf8' : '1px solid rgba(148,163,184,0.22)',
                          background: dnaYears === 5 ? 'rgba(56, 189, 248, 0.2)' : 'rgba(2, 6, 23, 0.55)',
                          color: dnaYears === 5 ? '#38bdf8' : '#94a3b8',
                          cursor: 'pointer',
                        }}
                      >
                        5Y
                      </button>
                      <button
                        type="button"
                        data-testid="dna-years-10y"
                        onClick={() => setDnaYears(10)}
                        style={{
                          padding: '2px 7px',
                          borderRadius: '4px',
                          fontSize: '0.64rem',
                          fontWeight: 800,
                          fontFamily: 'monospace',
                          border: dnaYears === 10 ? '1px solid #38bdf8' : '1px solid rgba(148,163,184,0.22)',
                          background: dnaYears === 10 ? 'rgba(56, 189, 248, 0.2)' : 'rgba(2, 6, 23, 0.55)',
                          color: dnaYears === 10 ? '#38bdf8' : '#94a3b8',
                          cursor: 'pointer',
                        }}
                      >
                        10Y
                      </button>
                      <button
                        type="button"
                        onClick={() => onFetchDna && onFetchDna(activeTicker, dnaYears, true)}
                        disabled={loadingDna}
                        style={{
                          padding: '2px 7px',
                          borderRadius: '4px',
                          border: '1px solid #ec4899',
                          background: 'rgba(236, 72, 153, 0.18)',
                          color: '#f472b6',
                          fontSize: '0.64rem',
                          fontWeight: 700,
                          cursor: 'pointer',
                        }}
                      >
                        {loadingDna ? '...' : 'Refresh'}
                      </button>
                    </div>
                  </div>

                  {loadingDna ? (
                    <div
                      style={{
                        background: 'rgba(15, 23, 42, 0.65)',
                        border: '1px solid rgba(236, 72, 153, 0.22)',
                        borderRadius: '8px',
                        padding: '1.1rem',
                        textAlign: 'center',
                        color: '#f472b6',
                        fontSize: '0.76rem',
                      }}
                    >
                      Profiling {dnaYears}-year empirical DNA, MAE stops &amp; SPY beta asymmetry for {activeTicker}...
                    </div>
                  ) : dnaData && !dnaData.error ? (
                    <>
                      {/* 1. Archetype & 6-Axis Empirical Fingerprint */}
                      {dnaData.archetype && dnaData.fingerprint && (
                        <div
                          data-testid="dna-archetype-card"
                          style={{
                            background: 'rgba(15, 23, 42, 0.7)',
                            border: `1px solid ${dnaData.archetype.color || '#38bdf8'}55`,
                            borderRadius: '8px',
                            padding: '0.6rem',
                            display: 'flex',
                            flexDirection: 'column',
                            gap: '0.42rem',
                          }}
                        >
                          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: '6px' }}>
                            <div>
                              <div style={{ fontSize: '0.8rem', fontWeight: 800, color: dnaData.archetype.color || '#38bdf8' }}>
                                {dnaData.archetype.icon} {dnaData.archetype.label}
                              </div>
                              <div style={{ fontSize: '0.62rem', color: '#94a3b8' }}>
                                {dnaData.archetype.secondary_trait}
                              </div>
                            </div>
                            <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'flex-end', gap: '2px', flexShrink: 0 }}>
                              {dnaData.history_window && (
                                <span
                                  style={{
                                    fontSize: '0.6rem',
                                    fontFamily: 'monospace',
                                    padding: '1px 5px',
                                    borderRadius: '4px',
                                    background: 'rgba(56, 189, 248, 0.14)',
                                    color: '#38bdf8',
                                    border: '1px solid rgba(56, 189, 248, 0.35)',
                                  }}
                                >
                                  {dnaData.history_window.years_covered}Y · {dnaData.history_window.trading_days}d
                                </span>
                              )}
                              {dnaData.personality_drift && (
                                <span
                                  title={dnaData.personality_drift.drift_summary}
                                  style={{
                                    fontSize: '0.58rem',
                                    fontFamily: 'monospace',
                                    fontWeight: 800,
                                    padding: '1px 5px',
                                    borderRadius: '4px',
                                    background: dnaData.personality_drift.drift_detected
                                      ? 'rgba(245, 158, 11, 0.18)'
                                      : 'rgba(16, 185, 129, 0.14)',
                                    color: dnaData.personality_drift.drift_detected ? '#fbbf24' : '#34d399',
                                    border: dnaData.personality_drift.drift_detected
                                      ? '1px solid rgba(245, 158, 11, 0.45)'
                                      : '1px solid rgba(16, 185, 129, 0.35)',
                                  }}
                                >
                                  {dnaData.personality_drift.drift_badge}
                                </span>
                              )}
                            </div>
                          </div>

                          <div style={{ fontSize: '0.68rem', color: '#cbd5e1', lineHeight: 1.38 }}>
                            {dnaData.archetype.summary}
                          </div>

                          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '0.32rem 0.55rem', paddingTop: '2px' }}>
                            {[
                              { key: 'trend_persistence', lbl: 'Trend Persist', color: '#38bdf8' },
                              { key: 'breakout_reliability', lbl: 'Breakout Edge', color: '#10b981' },
                              { key: 'shakeout_intensity', lbl: 'Shakeout Trap', color: '#f59e0b' },
                              { key: 'mean_reversion', lbl: 'Mean Reversion', color: '#22d3ee' },
                              { key: 'overnight_alpha_share', lbl: 'Overnight Alpha', color: '#a855f7' },
                              { key: 'volatility_temperament', lbl: 'Volatility Pulse', color: '#fb7185' },
                            ].map((ax) => {
                              const val = Number(dnaData.fingerprint[ax.key] || 0);
                              return (
                                <div key={ax.key} style={{ display: 'flex', flexDirection: 'column', gap: '2px' }}>
                                  <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.6rem', fontFamily: 'monospace' }}>
                                    <span style={{ color: '#94a3b8' }}>{ax.lbl}</span>
                                    <span style={{ color: '#e2e8f0', fontWeight: 700 }}>{val}</span>
                                  </div>
                                  <div style={{ height: '4px', borderRadius: '999px', background: 'rgba(148, 163, 184, 0.16)', overflow: 'hidden' }}>
                                    <div style={{ width: `${Math.min(100, Math.max(0, val))}%`, height: '100%', background: ax.color, borderRadius: '999px' }} />
                                  </div>
                                </div>
                              );
                            })}
                          </div>
                        </div>
                      )}

                      {/* 1.5. Ross Haber Tactical Stock Personality */}
                      {expertTickerData?.personality && (
                        <RossHaberPersonalityPanel personality={expertTickerData.personality} />
                      )}

                      {/* 2. 5-10Y Entry Strategy Backtest Matrix */}
                      {Array.isArray(dnaData.strategy_matrix) && dnaData.strategy_matrix.length > 0 && (
                        <div
                          data-testid="dna-strategy-matrix"
                          style={{
                            background: 'rgba(15, 23, 42, 0.65)',
                            border: '1px solid rgba(148, 163, 184, 0.18)',
                            borderRadius: '8px',
                            padding: '0.58rem',
                          }}
                        >
                          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '0.38rem' }}>
                            <span style={{ fontSize: '0.69rem', fontWeight: 800, color: '#38bdf8', textTransform: 'uppercase' }}>
                              📊 Historical Setup Edge ({dnaData.history_window?.requested_years || dnaYears}Y)
                            </span>
                            {dnaData.best_entry_style && (
                              <span style={{ fontSize: '0.6rem', fontFamily: 'monospace', color: '#34d399', fontWeight: 700 }}>
                                Best: {dnaData.best_entry_style.name}
                              </span>
                            )}
                          </div>
                          <div style={{ display: 'flex', flexDirection: 'column', gap: '3px', fontFamily: 'monospace', fontSize: '0.6rem' }}>
                            <div style={{ display: 'grid', gridTemplateColumns: '1.35fr 0.42fr 0.65fr 0.72fr 0.55fr 0.85fr', columnGap: '4px', color: '#64748b', padding: '0 4px', fontSize: '0.56rem' }}>
                              <span>Setup</span>
                              <span style={{ textAlign: 'right' }}>N</span>
                              <span style={{ textAlign: 'right' }}>20D W</span>
                              <span style={{ textAlign: 'right' }}>Avg</span>
                              <span style={{ textAlign: 'right' }}>PF</span>
                              <span style={{ textAlign: 'right' }}>Fit</span>
                            </div>
                            {dnaData.strategy_matrix.map((s) => {
                              const vColor =
                                s.verdict === 'BEST FIT' ? '#34d399' :
                                s.verdict === 'VIABLE' ? '#38bdf8' :
                                s.verdict === 'AVOID' ? '#fb7185' : '#94a3b8';
                              return (
                                <div
                                  key={s.id}
                                  style={{
                                    display: 'grid',
                                    gridTemplateColumns: '1.35fr 0.42fr 0.65fr 0.72fr 0.55fr 0.85fr',
                                    columnGap: '4px',
                                    alignItems: 'center',
                                    padding: '4px',
                                    borderRadius: '5px',
                                    background: s.verdict === 'BEST FIT' ? 'rgba(16, 185, 129, 0.1)' : 'rgba(2, 6, 23, 0.55)',
                                    border: s.verdict === 'BEST FIT' ? '1px solid rgba(16, 185, 129, 0.35)' : '1px solid transparent',
                                  }}
                                >
                                  <span style={{ color: '#e2e8f0', fontWeight: 700, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{s.name}</span>
                                  <span style={{ textAlign: 'right', color: '#94a3b8' }}>{s.trades}</span>
                                  <span style={{ textAlign: 'right', color: '#e2e8f0' }}>{s.win_rate_20d}%</span>
                                  <span style={{ textAlign: 'right', color: s.avg_ret_20d >= 0 ? '#34d399' : '#fb7185', fontWeight: 700 }}>
                                    {s.avg_ret_20d >= 0 ? '+' : ''}{s.avg_ret_20d}%
                                  </span>
                                  <span style={{ textAlign: 'right', color: vColor, fontWeight: 700 }}>{s.profit_factor_20d}</span>
                                  <span style={{ textAlign: 'right', color: vColor, fontWeight: 800, fontSize: '0.56rem' }}>{s.verdict}</span>
                                </div>
                              );
                            })}
                          </div>
                        </div>
                      )}

                      {/* 3. Stop-Loss & Shakeout Calibration */}
                      {dnaData.risk_calibration && (
                        <div
                          data-testid="dna-risk-card"
                          style={{
                            background: 'rgba(15, 23, 42, 0.65)',
                            border: '1px solid rgba(245, 158, 11, 0.25)',
                            borderRadius: '8px',
                            padding: '0.58rem',
                          }}
                        >
                          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '0.38rem' }}>
                            <span style={{ fontSize: '0.69rem', fontWeight: 800, color: '#fbbf24', textTransform: 'uppercase' }}>
                              🛡️ Stop &amp; Shakeout Calibration
                            </span>
                            <span style={{ fontSize: '0.61rem', fontFamily: 'monospace', color: '#94a3b8' }}>
                              Trail: <strong style={{ color: '#38bdf8' }}>{dnaData.risk_calibration.best_trailing_ma}</strong>
                            </span>
                          </div>
                          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '0.4rem', fontFamily: 'monospace', marginBottom: '0.4rem' }}>
                            <div style={{ background: 'rgba(2, 6, 23, 0.58)', padding: '5px 7px', borderRadius: '6px' }}>
                              <div style={{ fontSize: '0.58rem', color: '#94a3b8' }}>Optimal Anti-Shakeout Stop</div>
                              <div style={{ fontSize: '0.84rem', fontWeight: 800, color: '#fbbf24' }}>
                                -{dnaData.risk_calibration.recommended_stop_pct}%{' '}
                                <span style={{ fontSize: '0.64rem', color: '#cbd5e1' }}>
                                  ({dnaData.risk_calibration.recommended_stop_atr}x ATR)
                                </span>
                              </div>
                            </div>
                            <div style={{ background: 'rgba(2, 6, 23, 0.58)', padding: '5px 7px', borderRadius: '6px' }}>
                              <div style={{ fontSize: '0.58rem', color: '#94a3b8' }}>Winner MAE (n={dnaData.risk_calibration.winner_sample_n})</div>
                              <div style={{ fontSize: '0.79rem', fontWeight: 800, color: '#e2e8f0' }}>
                                Med {dnaData.risk_calibration.median_winner_mae_pct}% · P75 {dnaData.risk_calibration.p75_winner_mae_pct}%
                              </div>
                            </div>
                          </div>
                          {dnaData.risk_calibration.stop_out_rates && (
                            <div>
                              <div style={{ fontSize: '0.58rem', color: '#94a3b8', marginBottom: '3px', fontFamily: 'monospace' }}>
                                Premature Stop-Out Rate on Historical Winners:
                              </div>
                              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(4, 1fr)', gap: '4px', fontFamily: 'monospace' }}>
                                {[
                                  { k: '3pct', lbl: '-3% Stop' },
                                  { k: '5pct', lbl: '-5% Stop' },
                                  { k: '7pct', lbl: '-7% Stop' },
                                  { k: '10pct', lbl: '-10% Stop' },
                                ].map((st) => {
                                  const rate = Number(dnaData.risk_calibration.stop_out_rates[st.k] || 0);
                                  const col = rate >= 50 ? '#fb7185' : rate >= 25 ? '#fbbf24' : '#34d399';
                                  return (
                                    <div key={st.k} style={{ background: 'rgba(2, 6, 23, 0.55)', padding: '4px', borderRadius: '5px', textAlign: 'center' }}>
                                      <div style={{ fontSize: '0.56rem', color: '#94a3b8' }}>{st.lbl}</div>
                                      <div style={{ fontSize: '0.73rem', fontWeight: 800, color: col }}>{rate}%</div>
                                    </div>
                                  );
                                })}
                              </div>
                            </div>
                          )}
                        </div>
                      )}

                      {/* 4. Overnight vs Intraday & Gap DNA */}
                      {dnaData.gap_intraday_dna && (
                        <div
                          style={{
                            background: 'rgba(15, 23, 42, 0.65)',
                            border: '1px solid rgba(168, 85, 247, 0.25)',
                            borderRadius: '8px',
                            padding: '0.58rem',
                            fontFamily: 'monospace',
                          }}
                        >
                          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '0.35rem' }}>
                            <span style={{ fontSize: '0.69rem', fontWeight: 800, color: '#c084fc', fontFamily: 'sans-serif', textTransform: 'uppercase' }}>
                              🌙 Overnight vs. Intraday &amp; Gap DNA
                            </span>
                            <span style={{ fontSize: '0.6rem', color: '#d8b4fe', fontWeight: 700 }}>
                              {dnaData.gap_intraday_dna.dominant_session}
                            </span>
                          </div>
                          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '0.4rem', marginBottom: '0.35rem' }}>
                            <div style={{ background: 'rgba(2, 6, 23, 0.55)', padding: '5px 7px', borderRadius: '5px' }}>
                              <div style={{ fontSize: '0.57rem', color: '#94a3b8' }}>Overnight (Close→Open)</div>
                              <div style={{ fontSize: '0.76rem', fontWeight: 800, color: dnaData.gap_intraday_dna.overnight_cum_pct >= 0 ? '#c084fc' : '#fb7185' }}>
                                {dnaData.gap_intraday_dna.overnight_cum_pct >= 0 ? '+' : ''}{dnaData.gap_intraday_dna.overnight_cum_pct}%
                              </div>
                              <div style={{ fontSize: '0.57rem', color: '#64748b' }}>Win: {dnaData.gap_intraday_dna.overnight_win_rate}%</div>
                            </div>
                            <div style={{ background: 'rgba(2, 6, 23, 0.55)', padding: '5px 7px', borderRadius: '5px' }}>
                              <div style={{ fontSize: '0.57rem', color: '#94a3b8' }}>Intraday (Open→Close)</div>
                              <div style={{ fontSize: '0.76rem', fontWeight: 800, color: dnaData.gap_intraday_dna.intraday_cum_pct >= 0 ? '#34d399' : '#fb7185' }}>
                                {dnaData.gap_intraday_dna.intraday_cum_pct >= 0 ? '+' : ''}{dnaData.gap_intraday_dna.intraday_cum_pct}%
                              </div>
                              <div style={{ fontSize: '0.57rem', color: '#64748b' }}>Win: {dnaData.gap_intraday_dna.intraday_win_rate}%</div>
                            </div>
                          </div>
                          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '0.4rem', fontSize: '0.6rem', color: '#cbd5e1', background: 'rgba(2, 6, 23, 0.5)', padding: '5px 6px', borderRadius: '5px' }}>
                            <div>
                              <span style={{ color: '#94a3b8' }}>Gap ≥+2% ({dnaData.gap_intraday_dna.gap_up_count}x):</span>{' '}
                              <strong style={{ color: dnaData.gap_intraday_dna.gap_up_verdict === 'GAP & GO' ? '#34d399' : '#fbbf24' }}>
                                {dnaData.gap_intraday_dna.gap_up_follow_through_pct}% {dnaData.gap_intraday_dna.gap_up_verdict}
                              </strong>
                            </div>
                            <div>
                              <span style={{ color: '#94a3b8' }}>Gap ≤-2% ({dnaData.gap_intraday_dna.gap_down_count}x):</span>{' '}
                              <strong>{dnaData.gap_intraday_dna.gap_down_bounce_pct}% Bounce</strong>
                            </div>
                          </div>
                        </div>
                      )}

                      {/* 5. Beta Asymmetry & 12-Month Seasonality */}
                      {dnaData.regime_seasonality && (
                        <div
                          style={{
                            background: 'rgba(15, 23, 42, 0.65)',
                            border: '1px solid rgba(56, 189, 248, 0.2)',
                            borderRadius: '8px',
                            padding: '0.58rem',
                            fontFamily: 'monospace',
                          }}
                        >
                          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '0.35rem' }}>
                            <span style={{ fontSize: '0.69rem', fontWeight: 800, color: '#38bdf8', fontFamily: 'sans-serif', textTransform: 'uppercase' }}>
                              📅 Regime Beta &amp; 10Y Seasonality
                            </span>
                            <span style={{ fontSize: '0.59rem', color: '#94a3b8' }}>
                              SPY Corr {dnaData.regime_seasonality.spy_corr}
                            </span>
                          </div>
                          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(4, 1fr)', gap: '4px', marginBottom: '0.4rem' }}>
                            <div style={{ background: 'rgba(2, 6, 23, 0.55)', padding: '4px', borderRadius: '5px', textAlign: 'center' }}>
                              <div style={{ fontSize: '0.55rem', color: '#94a3b8' }}>Up Beta</div>
                              <div style={{ fontSize: '0.73rem', fontWeight: 800, color: '#34d399' }}>{dnaData.regime_seasonality.up_beta}x</div>
                            </div>
                            <div style={{ background: 'rgba(2, 6, 23, 0.55)', padding: '4px', borderRadius: '5px', textAlign: 'center' }}>
                              <div style={{ fontSize: '0.55rem', color: '#94a3b8' }}>Down Beta</div>
                              <div style={{ fontSize: '0.73rem', fontWeight: 800, color: '#fb7185' }}>{dnaData.regime_seasonality.down_beta}x</div>
                            </div>
                            <div style={{ background: 'rgba(2, 6, 23, 0.55)', padding: '4px', borderRadius: '5px', textAlign: 'center' }}>
                              <div style={{ fontSize: '0.55rem', color: '#94a3b8' }}>ADR %ile</div>
                              <div style={{ fontSize: '0.73rem', fontWeight: 800, color: '#fbbf24' }}>{dnaData.regime_seasonality.adr_percentile}%</div>
                            </div>
                            <div style={{ background: 'rgba(2, 6, 23, 0.55)', padding: '4px', borderRadius: '5px', textAlign: 'center' }}>
                              <div style={{ fontSize: '0.55rem', color: '#94a3b8' }}>Max DD</div>
                              <div style={{ fontSize: '0.73rem', fontWeight: 800, color: '#ef4444' }}>{dnaData.regime_seasonality.max_drawdown_pct}%</div>
                            </div>
                          </div>
                          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(6, 1fr)', gap: '3px' }}>
                            {(dnaData.regime_seasonality.monthly_stats || []).map((m) => {
                              const pos = m.avg_ret_pct >= 0;
                              return (
                                <div
                                  key={m.month}
                                  title={`${m.month}: Avg ${m.avg_ret_pct >= 0 ? '+' : ''}${m.avg_ret_pct}% | Win Rate ${m.win_rate_pct}% (${m.years_n}Y)`}
                                  style={{
                                    padding: '3px 2px',
                                    borderRadius: '4px',
                                    textAlign: 'center',
                                    background: pos ? 'rgba(16, 185, 129, 0.14)' : 'rgba(244, 63, 94, 0.14)',
                                    border: `1px solid ${pos ? 'rgba(16, 185, 129, 0.3)' : 'rgba(244, 63, 94, 0.3)'}`,
                                  }}
                                >
                                  <div style={{ fontSize: '0.56rem', color: '#94a3b8' }}>{m.month}</div>
                                  <div style={{ fontSize: '0.62rem', fontWeight: 800, color: pos ? '#34d399' : '#fb7185' }}>
                                    {m.avg_ret_pct >= 0 ? '+' : ''}{m.avg_ret_pct}%
                                  </div>
                                </div>
                              );
                            })}
                          </div>
                        </div>
                      )}

                      {/* 6. Custom Ticker Playbook Rules + Classic MA Respect Matrix */}
                      {Array.isArray(dnaData.playbook_rules) && dnaData.playbook_rules.length > 0 && (
                        <div
                          style={{
                            background: 'rgba(15, 23, 42, 0.65)',
                            border: '1px solid rgba(16, 185, 129, 0.25)',
                            borderRadius: '8px',
                            padding: '0.58rem',
                            display: 'flex',
                            flexDirection: 'column',
                            gap: '4px',
                          }}
                        >
                          <div style={{ fontSize: '0.69rem', fontWeight: 800, color: '#34d399', textTransform: 'uppercase', marginBottom: '2px' }}>
                            📜 Custom {activeTicker} Playbook Rules
                          </div>
                          {dnaData.playbook_rules.map((r) => (
                            <div
                              key={r.tag}
                              style={{
                                display: 'flex',
                                gap: '6px',
                                alignItems: 'flex-start',
                                fontSize: '0.67rem',
                                background: 'rgba(2, 6, 23, 0.52)',
                                padding: '4px 6px',
                                borderRadius: '5px',
                                borderLeft: `2px solid ${r.color}`,
                              }}
                            >
                              <span style={{ fontFamily: 'monospace', fontSize: '0.58rem', fontWeight: 800, color: r.color, minWidth: '38px' }}>
                                {r.tag}
                              </span>
                              <span style={{ color: '#cbd5e1', lineHeight: 1.35 }}>{r.text}</span>
                            </div>
                          ))}
                        </div>
                      )}

                      <div
                        style={{
                          background: 'rgba(15, 23, 42, 0.65)',
                          border: '1px solid rgba(236, 72, 153, 0.25)',
                          borderRadius: '8px',
                          padding: '0.58rem',
                          display: 'flex',
                          flexDirection: 'column',
                          gap: '0.45rem',
                          fontSize: '0.71rem',
                        }}
                      >
                        <div style={{ background: 'rgba(2,6,23,0.55)', padding: '7px', borderRadius: '6px' }}>
                          <div style={{ fontSize: '0.63rem', color: '#94a3b8', marginBottom: '4px' }}>
                            Moving Average Bounce Matrix
                          </div>
                          <div style={{ display: 'flex', justifyContent: 'space-between', fontFamily: 'monospace' }}>
                            {Object.entries(dnaData.ma_respect || {}).map(([ma, score]) => (
                              <div key={ma} style={{ textAlign: 'center' }}>
                                <div style={{ fontSize: '0.62rem', color: '#94a3b8' }}>{ma}</div>
                                <div style={{ fontWeight: 800, color: ma === dnaData.best_ma ? '#10b981' : '#e2e8f0' }}>
                                  {score}%
                                </div>
                              </div>
                            ))}
                          </div>
                          <div style={{ marginTop: '4px', fontSize: '0.65rem', color: '#10b981', fontWeight: 700 }}>
                            ► Primary Bounce Guard: {dnaData.best_ma} · Best Run &gt;10E: +{dnaData.max_run_above_10ema}%
                          </div>
                        </div>

                        <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '0.45rem', fontFamily: 'monospace' }}>
                          <div style={{ background: 'rgba(2,6,23,0.55)', padding: '6px 8px', borderRadius: '6px' }}>
                            <div style={{ fontSize: '0.6rem', color: '#94a3b8' }}>Max Ext. 50-SMA</div>
                            <div style={{ fontSize: '0.86rem', fontWeight: 800, color: '#f59e0b' }}>
                              +{dnaData.max_ext_50}%
                            </div>
                          </div>
                          <div style={{ background: 'rgba(2,6,23,0.55)', padding: '6px 8px', borderRadius: '6px' }}>
                            <div style={{ fontSize: '0.6rem', color: '#94a3b8' }}>Max Ext. 200-SMA</div>
                            <div style={{ fontSize: '0.86rem', fontWeight: 800, color: '#ef4444' }}>
                              +{dnaData.max_ext_200}%
                            </div>
                          </div>
                        </div>

                        <div style={{ background: 'rgba(2,6,23,0.55)', padding: '7px', borderRadius: '6px' }}>
                          <div style={{ color: '#cbd5e1', lineHeight: 1.38, fontSize: '0.67rem' }}>{dnaData.whale_insight}</div>
                          {dnaData.personality_drift && (
                            <div style={{ color: '#94a3b8', lineHeight: 1.35, fontSize: '0.63rem', marginTop: '3px' }}>
                              {dnaData.personality_drift.drift_summary}
                            </div>
                          )}
                        </div>
                      </div>
                    </>
                  ) : (
                    <div style={{ fontSize: '0.73rem', color: '#94a3b8', padding: '0.5rem' }}>
                      Click &quot;Refresh&quot; to compute 5–10Y empirical stock personality profile.
                    </div>
                  )}
                </div>
              )}

              {/* =============================================================== */}
              {/* DOCK TAB 4: FUNDAMENTALS, AI AGENT INSIGHT & LIVE NEWS          */}
              {/* =============================================================== */}
              {dockTab === 'fund_news' && (
                <>
                  {expertTickerData?.agent_insight && (
                    <div
                      style={{
                        background: 'rgba(168, 85, 247, 0.07)',
                        border: '1px solid rgba(168, 85, 247, 0.35)',
                        borderRadius: '8px',
                        padding: '0.65rem',
                      }}
                    >
                      <div style={{ fontSize: '0.74rem', fontWeight: 800, color: '#c084fc', marginBottom: '0.35rem' }}>
                        🤖 AI QUANT COUNCIL OBSERVATION
                      </div>
                      <div style={{ fontSize: '0.73rem', color: '#e2e8f0', lineHeight: 1.48 }}>
                        {expertTickerData.agent_insight}
                      </div>
                    </div>
                  )}

                  {expertTickerData?.fundamentals && (
                    <div
                      style={{
                        background: 'rgba(15, 23, 42, 0.65)',
                        border: '1px solid rgba(148, 163, 184, 0.14)',
                        borderRadius: '8px',
                        padding: '0.65rem',
                      }}
                    >
                      <div style={{ fontSize: '0.74rem', fontWeight: 800, color: '#f59e0b', marginBottom: '0.45rem' }}>
                        🏛️ CORE FUNDAMENTAL VITALS
                      </div>
                      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '0.45rem', fontFamily: 'monospace' }}>
                        <div style={{ background: 'rgba(2,6,23,0.55)', padding: '6px 8px', borderRadius: '6px' }}>
                          <div style={{ fontSize: '0.64rem', color: '#94a3b8' }}>Rev Growth YoY</div>
                          <div
                            style={{
                              fontSize: '0.9rem',
                              fontWeight: 800,
                              color: (expertTickerData.fundamentals.revenue_growth || 0) > 20 ? '#10b981' : '#f8fafc',
                            }}
                          >
                            {expertTickerData.fundamentals.is_etf || expertTickerData.fundamentals.revenue_growth == null
                              ? 'ETF (N/A)'
                              : `${expertTickerData.fundamentals.revenue_growth.toFixed(1)}%`}
                          </div>
                        </div>
                        <div style={{ background: 'rgba(2,6,23,0.55)', padding: '6px 8px', borderRadius: '6px' }}>
                          <div style={{ fontSize: '0.64rem', color: '#94a3b8' }}>Profit Margin</div>
                          <div
                            style={{
                              fontSize: '0.9rem',
                              fontWeight: 800,
                              color: (expertTickerData.fundamentals.profit_margin || 0) > 15 ? '#10b981' : '#f8fafc',
                            }}
                          >
                            {expertTickerData.fundamentals.is_etf || expertTickerData.fundamentals.profit_margin == null
                              ? 'ETF (N/A)'
                              : `${expertTickerData.fundamentals.profit_margin.toFixed(1)}%`}
                          </div>
                        </div>
                        <div style={{ background: 'rgba(2,6,23,0.55)', padding: '6px 8px', borderRadius: '6px' }}>
                          <div style={{ fontSize: '0.64rem', color: '#94a3b8' }}>Return on Equity</div>
                          <div
                            style={{
                              fontSize: '0.9rem',
                              fontWeight: 800,
                              color: (expertTickerData.fundamentals.roe || 0) > 15 ? '#10b981' : '#f8fafc',
                            }}
                          >
                            {expertTickerData.fundamentals.is_etf || expertTickerData.fundamentals.roe == null
                              ? 'ETF (N/A)'
                              : `${expertTickerData.fundamentals.roe.toFixed(1)}%`}
                          </div>
                        </div>
                        <div style={{ background: 'rgba(2,6,23,0.55)', padding: '6px 8px', borderRadius: '6px' }}>
                          <div style={{ fontSize: '0.64rem', color: '#94a3b8' }}>PEG Ratio</div>
                          <div style={{ fontSize: '0.9rem', fontWeight: 800, color: '#38bdf8' }}>
                            {expertTickerData.fundamentals.is_etf || !expertTickerData.fundamentals.peg_ratio
                              ? 'N/A'
                              : expertTickerData.fundamentals.peg_ratio.toFixed(2)}
                          </div>
                        </div>
                      </div>
                    </div>
                  )}

                  {expertTickerData?.news && expertTickerData.news.length > 0 && (
                    <div
                      style={{
                        background: 'rgba(15, 23, 42, 0.65)',
                        border: '1px solid rgba(148, 163, 184, 0.14)',
                        borderRadius: '8px',
                        padding: '0.65rem',
                      }}
                    >
                      <div style={{ fontSize: '0.74rem', fontWeight: 800, color: '#ec4899', marginBottom: '0.45rem' }}>
                        📰 LIVE CATALYST NEWS WIRE
                      </div>
                      <div style={{ display: 'flex', flexDirection: 'column', gap: '0.45rem' }}>
                        {expertTickerData.news.map((headline, idx) => (
                          <div
                            key={idx}
                            style={{
                              fontSize: '0.72rem',
                              color: '#cbd5e1',
                              lineHeight: 1.4,
                              paddingBottom: idx < expertTickerData.news.length - 1 ? '0.45rem' : 0,
                              borderBottom:
                                idx < expertTickerData.news.length - 1
                                  ? '1px dashed rgba(148,163,184,0.14)'
                                  : 'none',
                            }}
                          >
                            <span style={{ color: '#ec4899', marginRight: '5px' }}>▶</span>
                            {headline}
                          </div>
                        ))}
                      </div>
                    </div>
                  )}
                </>
              )}

              {/* =============================================================== */}
              {/* DOCK TAB 5: PIVOT BREAKOUT PROBABILITY ENGINE (PBPE)            */}
              {/* =============================================================== */}
              {dockTab === 'pbpe_breakout' && (
                <div data-testid="dc-pbpe-panel" style={{ display: 'flex', flexDirection: 'column', gap: '0.55rem' }}>
                  {/* Controls: Timeframe + Pivot Type + Custom Pivot Override */}
                  <div
                    style={{
                      background: 'rgba(15, 23, 42, 0.8)',
                      border: '1px solid rgba(56, 189, 248, 0.25)',
                      borderRadius: '8px',
                      padding: '0.55rem',
                      display: 'flex',
                      flexDirection: 'column',
                      gap: '0.45rem',
                    }}
                  >
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '0.35rem', flexWrap: 'wrap' }}>
                      <div style={{ display: 'flex', gap: '3px' }}>
                        {['1D', '15m', '5m'].map((tfOpt) => (
                          <button
                            key={tfOpt}
                            type="button"
                            onClick={() => setPbpeTf(tfOpt)}
                            style={{
                              padding: '3px 8px',
                              borderRadius: '5px',
                              border: `1px solid ${pbpeTf === tfOpt ? '#38bdf8' : 'rgba(148,163,184,0.2)'}`,
                              background: pbpeTf === tfOpt ? 'rgba(56,189,248,0.18)' : 'rgba(2,6,23,0.6)',
                              color: pbpeTf === tfOpt ? '#38bdf8' : '#94a3b8',
                              fontSize: '0.68rem',
                              fontWeight: 700,
                              cursor: 'pointer',
                            }}
                          >
                            {tfOpt}
                          </button>
                        ))}
                      </div>
                      <div style={{ display: 'flex', gap: '3px' }}>
                        {[{ id: 'RESISTANCE', lbl: 'RES' }, { id: 'SUPPORT', lbl: 'SUP' }].map((pt) => (
                          <button
                            key={pt.id}
                            type="button"
                            onClick={() => setPbpePivotType(pt.id)}
                            style={{
                              padding: '3px 8px',
                              borderRadius: '5px',
                              border: `1px solid ${pbpePivotType === pt.id ? '#a78bfa' : 'rgba(148,163,184,0.2)'}`,
                              background: pbpePivotType === pt.id ? 'rgba(167,139,250,0.18)' : 'rgba(2,6,23,0.6)',
                              color: pbpePivotType === pt.id ? '#c4b5fd' : '#94a3b8',
                              fontSize: '0.68rem',
                              fontWeight: 700,
                              cursor: 'pointer',
                            }}
                          >
                            {pt.lbl}
                          </button>
                        ))}
                      </div>
                    </div>

                    <div style={{ display: 'flex', gap: '3px', flexWrap: 'wrap' }}>
                      {[
                        { id: 'auto', lbl: 'Auto' },
                        { id: 'horizontal', lbl: 'Horiz' },
                        { id: 'trendline', lbl: 'Trend' },
                        { id: 'avwap', lbl: 'AVWAP' },
                        { id: 'ma', lbl: 'MA' },
                      ].map((pm) => (
                        <button
                          key={pm.id}
                          type="button"
                          onClick={() => setPbpePivotMode(pm.id)}
                          style={{
                            padding: '2px 7px',
                            borderRadius: '4px',
                            border: `1px solid ${pbpePivotMode === pm.id ? '#10b981' : 'rgba(148,163,184,0.18)'}`,
                            background: pbpePivotMode === pm.id ? 'rgba(16,185,129,0.18)' : 'rgba(2,6,23,0.55)',
                            color: pbpePivotMode === pm.id ? '#34d399' : '#94a3b8',
                            fontSize: '0.64rem',
                            fontWeight: 700,
                            cursor: 'pointer',
                          }}
                        >
                          {pm.lbl}
                        </button>
                      ))}
                    </div>

                    <form
                      onSubmit={(e) => {
                        e.preventDefault();
                        fetchPbpe(activeTicker, pbpeTf, pbpePivotType, pbpePivotInput, pbpePivotMode);
                      }}
                      style={{ display: 'flex', gap: '0.35rem', alignItems: 'center' }}
                    >
                      <input
                        type="number"
                        step="0.01"
                        placeholder={pbpeData?.pivot_price ? `Auto Pivot: $${pbpeData.pivot_price}` : 'Custom Pivot $'}
                        value={pbpePivotInput}
                        onChange={(e) => setPbpePivotInput(e.target.value)}
                        style={{
                          flex: 1,
                          background: 'rgba(2,6,23,0.85)',
                          border: '1px solid rgba(148,163,184,0.25)',
                          borderRadius: '5px',
                          padding: '4px 7px',
                          color: '#f8fafc',
                          fontSize: '0.72rem',
                          fontFamily: 'monospace',
                        }}
                      />
                      <button
                        type="submit"
                        disabled={pbpeLoading}
                        style={{
                          padding: '4px 10px',
                          borderRadius: '5px',
                          border: '1px solid rgba(16,185,129,0.5)',
                          background: 'rgba(16,185,129,0.16)',
                          color: '#10b981',
                          fontSize: '0.7rem',
                          fontWeight: 800,
                          cursor: 'pointer',
                        }}
                      >
                        {pbpeLoading ? '...' : 'Score'}
                      </button>
                    </form>
                  </div>

                  {pbpeLoading && !pbpeData && (
                    <div style={{ padding: '1rem', textAlign: 'center', color: '#94a3b8', fontSize: '0.76rem' }}>
                      Scoring PBPE pillars for {activeTicker}...
                    </div>
                  )}

                  {pbpeData && !pbpeData.error && (() => {
                    const pProb = Number(pbpeData.total_probability || 0);
                    const pReg = pbpeData.regime_classification || 'NEUTRAL_CONSOLIDATION';
                    const pColor = pReg === 'ABSORPTION_SQUEEZE' ? '#10b981' : pReg === 'DISTRIBUTION_TRAP' ? '#f43f5e' : '#f59e0b';
                    const sc = pbpeData.scores || {};
                    const tel = pbpeData.key_telemetry || {};
                    const guid = pbpeData.execution_guidance || {};
                    const amt = pbpeData.amt_context || null;
                    const pillarRows = [
                      { label: 'A: Structural Compression', val: sc.pillar_a_structural ?? 0, max: 30, col: '#38bdf8' },
                      { label: 'B: Volume & CVD Absorption', val: sc.pillar_b_microstructure ?? 0, max: 35, col: '#a78bfa' },
                      {
                        label: pbpeData.options_available ? 'C: Dealer GEX & IV Skew' : 'C: Options (Re-normalized A+B+D)',
                        val: pbpeData.options_available ? (sc.pillar_c_options ?? 0) : 0,
                        max: 20,
                        col: '#fbbf24',
                        disabled: !pbpeData.options_available,
                      },
                      { label: 'D: Live Trigger Confirm', val: sc.pillar_d_trigger ?? 0, max: 15, col: '#10b981' },
                    ];

                    return (
                      <>
                        {/* Headline Probability Card */}
                        <div
                          style={{
                            background: 'linear-gradient(145deg, rgba(15,23,42,0.92), rgba(2,6,23,0.96))',
                            border: `1px solid ${pColor}66`,
                            borderRadius: '8px',
                            padding: '0.65rem',
                            display: 'flex',
                            flexDirection: 'column',
                            gap: '0.4rem',
                          }}
                        >
                          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '4px' }}>
                            <div>
                              <div style={{ fontSize: '0.62rem', color: '#94a3b8', fontWeight: 700 }}>
                                BREAKOUT SUCCESS PROBABILITY ({pbpeData.timeframe})
                              </div>
                              <div style={{ fontSize: '1.35rem', fontWeight: 900, fontFamily: 'monospace', color: pColor }}>
                                {pProb.toFixed(1)}%
                                <span style={{ fontSize: '0.68rem', marginLeft: '5px', color: '#cbd5e1' }}>
                                  ({pbpeData.confidence_tier})
                                </span>
                              </div>
                            </div>
                            <span
                              style={{
                                padding: '3px 6px',
                                borderRadius: '5px',
                                background: `${pColor}1f`,
                                border: `1px solid ${pColor}66`,
                                color: pColor,
                                fontSize: '0.6rem',
                                fontWeight: 800,
                                fontFamily: 'monospace',
                              }}
                            >
                              {pReg}
                            </span>
                          </div>

                          <div style={{ display: 'flex', justifyContent: 'space-between', flexWrap: 'wrap', gap: '4px', fontSize: '0.67rem', fontFamily: 'monospace', color: '#cbd5e1' }}>
                            <span>Pivot: <strong style={{ color: '#38bdf8' }}>${pbpeData.pivot_price}</strong> ({pbpeData.pivot_source})</span>
                            <span>Dist: <strong style={{ color: pbpeData.dist_to_pivot_pct >= 0 ? '#10b981' : '#f59e0b' }}>{pbpeData.dist_to_pivot_pct}%</strong> · {pbpeData.trigger_status}</span>
                          </div>
                        </div>

                        {/* 4 Pillar Bars */}
                        <div
                          style={{
                            background: 'rgba(15,23,42,0.72)',
                            border: '1px solid rgba(148,163,184,0.16)',
                            borderRadius: '8px',
                            padding: '0.6rem',
                            display: 'flex',
                            flexDirection: 'column',
                            gap: '0.45rem',
                          }}
                        >
                          <div style={{ fontSize: '0.68rem', fontWeight: 800, color: '#cbd5e1' }}>PILLAR SCORE BREAKDOWN</div>
                          {pillarRows.map((pr) => {
                            const pct = pr.disabled ? 0 : Math.min(100, Math.round((Number(pr.val) / pr.max) * 100));
                            return (
                              <div key={pr.label}>
                                <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.66rem', marginBottom: '2px', color: pr.disabled ? '#64748b' : '#e2e8f0' }}>
                                  <span>{pr.label}</span>
                                  <span style={{ fontFamily: 'monospace', fontWeight: 800 }}>
                                    {pr.disabled ? 'N/A' : `${pr.val}/${pr.max}`}
                                  </span>
                                </div>
                                <div style={{ width: '100%', height: '6px', background: 'rgba(2,6,23,0.9)', borderRadius: '4px', overflow: 'hidden' }}>
                                  <div style={{ width: `${pct}%`, height: '100%', background: pr.col, borderRadius: '4px' }} />
                                </div>
                              </div>
                            );
                          })}
                        </div>

                        {/* Key Telemetry Grid */}
                        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(2, minmax(0, 1fr))', gap: '0.35rem', fontFamily: 'monospace', width: '100%' }}>
                          {[
                            { k: 'TOUCHES / WICKS', v: `${tel.touch_count ?? 0}x · ${tel.wick_ratio_trend || '—'}` },
                            { k: 'PULLBACK / ATR14', v: `${tel.pullback_compression_atr ?? 0}x (${tel.higher_lows_confirmed ? 'HL ✓' : 'No HL'})` },
                            { k: 'REJ VOL TREND', v: tel.rejection_vol_trend || '—' },
                            {
                              k: 'POC MIGRATION',
                              v: tel.poc_early
                                ? `$${tel.poc_early} ➔ $${tel.poc_price ?? 0} (${(tel.poc_shift_pct ?? 0) >= 0 ? '+' : ''}${tel.poc_shift_pct ?? 0}%)`
                                : `$${tel.poc_price ?? 0} (${tel.poc_shift || '—'})`,
                            },
                            { k: 'CVD ABSORPTION*', v: tel.cvd_divergence || 'NEUTRAL' },
                            { k: 'DEALER GEX', v: `${tel.gex_regime || 'N/A'}${tel.call_wall ? ` (CW $${tel.call_wall})` : ''}` },
                            { k: 'IV SKEW Δ / CALL%', v: `${tel.skew_delta_25d ?? '—'} / ${tel.call_vol_pct ?? '—'}%` },
                            { k: 'RVOL / CLOSE PCT', v: `${tel.rvol ?? 0}x / ${Math.round((tel.bar_close_pct || 0) * 100)}%` },
                          ].map((item) => (
                            <div key={item.k} style={{ minWidth: 0, overflow: 'hidden', background: 'rgba(2,6,23,0.65)', border: '1px solid rgba(148,163,184,0.12)', borderRadius: '6px', padding: '5px 7px' }}>
                              <div style={{ fontSize: '0.55rem', color: '#64748b', whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>{item.k}</div>
                              <div style={{ fontSize: '0.65rem', fontWeight: 700, color: '#e2e8f0', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }} title={String(item.v)}>
                                {item.v}
                              </div>
                            </div>
                          ))}
                        </div>

                        {/* AMT Value Area & POC Migration Panel */}
                        {amt && (
                          <div
                            style={{
                              background: 'rgba(15,23,42,0.72)',
                              border: amt.tpo_conflict
                                ? '1px solid rgba(244,63,94,0.55)'
                                : '1px solid rgba(56,189,248,0.24)',
                              borderRadius: '8px',
                              padding: '0.55rem',
                              display: 'flex',
                              flexDirection: 'column',
                              gap: '0.4rem',
                              fontFamily: 'monospace',
                            }}
                          >
                            {(() => {
                              const vaState = String(amt.va_migration_state || 'VA_BALANCED_COIL');
                              const isUp = vaState.includes('HIGHER');
                              const isDn = vaState.includes('LOWER');
                              const vaColor = isUp ? (vaState === 'VA_MIGRATING_HIGHER' ? '#10b981' : '#38bdf8') : isDn ? '#f43f5e' : '#94a3b8';
                              const vaIcon = vaState === 'VA_MIGRATING_HIGHER' ? '📈' : isUp ? '📐' : isDn ? '⬇️' : '⚖️';
                              const stepArrow = isDn || pbpePivotType === 'SUPPORT' ? '↓' : '↑';
                              const vaText = `${vaIcon} ${vaState.replace('VA_', '').replace(/_/g, ' ')}${(amt.va_consec_steps || 0) > 0 ? ` (${amt.va_consec_steps}${stepArrow})` : ''}`;
                              const vaWindowLbl = String(amt.va_window_label || (pbpeTf === '1D' ? 'PREV 5D -> 5D' : 'EARLY -> RECENT')).replace('->', '➔');
                              const ve = amt.va_early || {};
                              const vr = amt.va_recent || {};
                              const pocD = Number(amt.poc_delta_pct || 0);
                              const pocShPct = Number(amt.poc_shift_pct || 0);
                              return (
                                <>
                                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '4px' }}>
                                    <span style={{ fontSize: '0.64rem', fontWeight: 800, color: '#cbd5e1' }}>
                                      📐 VALUE AREA & POC MIGRATION
                                    </span>
                                    <span
                                      style={{
                                        fontSize: '0.59rem',
                                        fontWeight: 900,
                                        padding: '2px 6px',
                                        borderRadius: '4px',
                                        background: `${vaColor}20`,
                                        border: `1px solid ${vaColor}55`,
                                        color: vaColor,
                                      }}
                                    >
                                      {vaText}
                                    </span>
                                  </div>

                                  <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '0.35rem', fontSize: '0.62rem' }}>
                                    <div style={{ background: 'rgba(2,6,23,0.65)', padding: '4px 6px', borderRadius: '5px', border: '1px solid rgba(148,163,184,0.1)' }}>
                                      <div style={{ fontSize: '0.52rem', color: '#64748b' }}>VA SHIFT ({vaWindowLbl})</div>
                                      <div style={{ color: '#e2e8f0', fontWeight: 700 }}>
                                        ${ve.val ?? '—'}–${ve.vah ?? '—'} ➔ <span style={{ color: vaColor }}>${vr.val ?? '—'}–${vr.vah ?? '—'}</span>
                                      </div>
                                    </div>
                                    <div style={{ background: 'rgba(2,6,23,0.65)', padding: '4px 6px', borderRadius: '5px', border: '1px solid rgba(148,163,184,0.1)' }}>
                                      <div style={{ fontSize: '0.52rem', color: '#64748b' }}>POC MIGRATION & POSITION</div>
                                      <div style={{ color: '#fbbf24', fontWeight: 700 }}>
                                        ${amt.poc_early ?? 0} ➔ ${amt.poc_price ?? 0} ({pocShPct >= 0 ? '+' : ''}{pocShPct}%) · {(amt.price_vs_va || '').replace(/_/g, ' ')}
                                      </div>
                                    </div>
                                  </div>

                                  <div style={{ display: 'flex', flexWrap: 'wrap', gap: '4px', fontSize: '0.59rem' }}>
                                    <span style={{ padding: '1px 5px', borderRadius: '4px', background: 'rgba(56,189,248,0.12)', border: '1px solid rgba(56,189,248,0.3)', color: '#7dd3fc' }}>
                                      {(amt.profile_shape || 'D_SHAPE').replace('_', '-')}
                                    </span>
                                    <span style={{ padding: '1px 5px', borderRadius: '4px', background: pocD >= 0 ? 'rgba(16,185,129,0.14)' : 'rgba(244,63,94,0.14)', border: `1px solid ${pocD >= 0 ? 'rgba(16,185,129,0.35)' : 'rgba(244,63,94,0.35)'}`, color: pocD >= 0 ? '#34d399' : '#fda4af' }}>
                                      POC Δ {pocD >= 0 ? '+' : ''}{pocD}%
                                    </span>
                                    {amt.overhead_hvn_wall && (
                                      <span style={{ padding: '1px 5px', borderRadius: '4px', background: 'rgba(245,158,11,0.16)', border: '1px solid rgba(245,158,11,0.45)', color: '#fde68a' }}>
                                        ⚠️ HVN Wall ${amt.overhead_hvn_wall.price} ({amt.overhead_hvn_wall.dist_pct >= 0 ? '+' : ''}{amt.overhead_hvn_wall.dist_pct}%)
                                      </span>
                                    )}
                                    {amt.nearest_nvpoc && (
                                      <span style={{ padding: '1px 5px', borderRadius: '4px', background: 'rgba(236,72,153,0.14)', border: '1px solid rgba(236,72,153,0.4)', color: '#f9a8d4' }}>
                                        🧲 nVPOC ${amt.nearest_nvpoc.price} ({amt.nearest_nvpoc.dist_pct >= 0 ? '+' : ''}{amt.nearest_nvpoc.dist_pct}%)
                                      </span>
                                    )}
                                  </div>

                                  {(amt.tpo_day_type || amt.tpo_conflict || amt.session_va_vs_prev) && (
                                    <div
                                      style={{
                                        padding: '4px 6px',
                                        borderRadius: '5px',
                                        fontSize: '0.6rem',
                                        background: amt.tpo_conflict ? 'rgba(244,63,94,0.16)' : 'rgba(2,6,23,0.7)',
                                        border: amt.tpo_conflict ? '1px solid rgba(244,63,94,0.5)' : '1px solid rgba(251,191,36,0.3)',
                                        color: amt.tpo_conflict ? '#fda4af' : '#fde68a',
                                      }}
                                    >
                                      {amt.tpo_conflict ? (
                                        <strong>
                                          ⚠ {amt.tpo_conflict_reason || 'INTRADAY TPO CONFLICT'} (-10% PBPE)
                                        </strong>
                                      ) : (
                                        <span>
                                          {amt.tpo_day_type ? (
                                            <>
                                              TPO: <strong>{amt.tpo_day_type.replace(/_/g, ' ')}</strong> • Intra POC:{' '}
                                              <strong>{amt.tpo_intraday_poc_migration?.replace('_', ' ') || 'FLAT'}</strong>
                                              {amt.tpo_eighty_pct_rule && amt.tpo_eighty_pct_rule !== 'NONE'
                                                ? ` • 80% ${amt.tpo_eighty_pct_rule.replace('_', ' ')}`
                                                : ''}
                                              {amt.session_va_vs_prev ? ' • ' : ''}
                                            </>
                                          ) : null}
                                          {amt.session_va_vs_prev ? (
                                            <>
                                              Today VA: <strong>{String(amt.session_va_vs_prev).replace(/_/g, ' ')}</strong>
                                            </>
                                          ) : null}
                                        </span>
                                      )}
                                    </div>
                                  )}
                                </>
                              );
                            })()}
                          </div>
                        )}

                        {/* Execution Guidance, R:R Target Ladder & RTH Gate */}
                        <div
                          style={{
                            background: 'rgba(2,6,23,0.75)',
                            border: `1px solid ${guid.rth_telegram_eligible ? 'rgba(16,185,129,0.45)' : 'rgba(148,163,184,0.2)'}`,
                            borderRadius: '8px',
                            padding: '0.55rem',
                            display: 'flex',
                            flexDirection: 'column',
                            gap: '0.35rem',
                            fontSize: '0.68rem',
                          }}
                        >
                          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', fontFamily: 'monospace', flexWrap: 'wrap', gap: '4px' }}>
                            <strong style={{ color: pColor }}>ACTION: {guid.action}</strong>
                            <span style={{ color: guid.rth_telegram_eligible ? '#10b981' : '#94a3b8', fontSize: '0.61rem', fontWeight: 700 }}>
                              TG RTH Gate: {guid.rth_telegram_eligible ? 'ELIGIBLE ✓' : 'FILTERED'}
                            </span>
                          </div>

                          {/* R:R Target Ladder */}
                          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(4, minmax(0, 1fr))', gap: '3px', fontFamily: 'monospace', background: 'rgba(15,23,42,0.7)', padding: '4px 6px', borderRadius: '5px' }}>
                            <div style={{ minWidth: 0 }}>
                              <div style={{ fontSize: '0.52rem', color: '#64748b' }}>TRIG</div>
                              <div style={{ color: '#38bdf8', fontWeight: 800, fontSize: '0.65rem' }}>${guid.breakout_trigger}</div>
                            </div>
                            <div style={{ minWidth: 0 }}>
                              <div style={{ fontSize: '0.52rem', color: '#64748b' }}>T1 (2R)</div>
                              <div style={{ color: '#10b981', fontWeight: 800, fontSize: '0.65rem' }}>${guid.t1_target ?? '—'}</div>
                            </div>
                            <div style={{ minWidth: 0 }}>
                              <div style={{ fontSize: '0.52rem', color: '#64748b' }}>T2 (3.5R)</div>
                              <div style={{ color: '#fbbf24', fontWeight: 800, fontSize: '0.65rem' }}>${guid.t2_target ?? '—'}</div>
                            </div>
                            <div style={{ minWidth: 0 }}>
                              <div style={{ fontSize: '0.52rem', color: '#64748b' }}>STOP (-{guid.risk_pct ?? 0}%)</div>
                              <div style={{ color: '#f43f5e', fontWeight: 800, fontSize: '0.65rem' }}>${guid.invalidation_level}</div>
                            </div>
                          </div>

                          {/* MTF Confluence & Macro Sizing Strip */}
                          {pbpeData.mtf_confluence && (
                            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', fontFamily: 'monospace', fontSize: '0.62rem', background: 'rgba(15,23,42,0.55)', padding: '4px 6px', borderRadius: '5px', flexWrap: 'wrap', gap: '3px' }}>
                              <span style={{ color: '#cbd5e1' }}>
                                MTF: <strong>1D {pbpeData.mtf_confluence.htf_prob}%</strong> × <strong>15m {pbpeData.mtf_confluence.ltf_prob}%</strong>
                              </span>
                              <span style={{ color: pbpeData.mtf_confluence.alignment?.includes('SQUEEZE') ? '#10b981' : pbpeData.mtf_confluence.alignment?.includes('TRAP') ? '#f43f5e' : '#38bdf8', fontWeight: 800 }}>
                                {pbpeData.mtf_confluence.alignment}
                              </span>
                            </div>
                          )}

                          {pbpeData.macro_context && (
                            <div style={{ fontSize: '0.62rem', fontFamily: 'monospace', color: '#cbd5e1' }}>
                              Macro ({pbpeData.macro_context.regime} {pbpeData.macro_context.score}):{' '}
                              <strong style={{ color: '#fbbf24' }}>{pbpeData.macro_context.size_guidance}</strong>
                            </div>
                          )}

                          <div style={{ color: '#94a3b8', lineHeight: 1.35 }}>{guid.summary}</div>

                          {pbpeBacktest?.headline && (
                            <div data-testid="dc-pbpe-proof-strip" style={{ borderTop: '1px dashed rgba(148,163,184,0.18)', paddingTop: '4px', fontSize: '0.6rem', fontFamily: 'monospace', color: '#94a3b8', display: 'flex', justifyContent: 'space-between', flexWrap: 'wrap', gap: '3px' }}>
                              <span>
                                OOS Proof ({pbpeBacktest.total_events?.toLocaleString()} tests):{' '}
                                <strong style={{ color: '#10b981' }}>SQZ {pbpeBacktest.headline.squeeze_win_rate_pct}%</strong> vs{' '}
                                <strong style={{ color: '#f43f5e' }}>TRAP {pbpeBacktest.headline.trap_win_rate_pct}%</strong>
                              </span>
                              <strong style={{ color: '#38bdf8' }}>PF {pbpeBacktest.headline.squeeze_profit_factor}x</strong>
                            </div>
                          )}

                          <div style={{ color: '#64748b', fontSize: '0.57rem' }}>
                            *CVD uses bar close-location proxy ({tel.cvd_method || 'bar_clv_proxy'}) · RVOL: {tel.rvol_mode || 'completed_bar'} · VSA: {tel.vsa_signal || 'NEUTRAL'}
                          </div>
                        </div>
                      </>
                    );
                  })()}
                </div>
              )}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
