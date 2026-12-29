import React, { useState, useEffect, useMemo, useRef, useCallback } from 'react';
import { 
  Flame, TrendingUp, TrendingDown, ShieldCheck, ShieldAlert, CheckCircle2, 
  Zap, Search, RefreshCw, Layers, Info, ChevronRight, ChevronLeft, X, ArrowUpRight, 
  ArrowDownRight, Sparkles, Target, Activity, Calendar, BarChart2, Award, 
  Crosshair, Clock, AlertTriangle, Compass, Check, AlertCircle, Percent, Copy, ExternalLink,
  ZoomIn, ZoomOut, RotateCcw, Maximize2, Play, Pause, Navigation, Eye, EyeOff,
  SkipBack, SkipForward, ArrowLeft, Sliders, Download, ChevronDown, ChevronUp
} from 'lucide-react';
import TerminalInfoGuide, { STAGE_CANSLIM_GUIDE_TABS } from './TerminalInfoGuide';
import './StageCanslimScreener.css';

// 12 Sub-Stages Definitions for the Visual Lifecycle Curve
const SUB_STAGES_LIST = [
  { id: '1A', name: 'Selling Climax', stage: 'Stage 1', phase: 'Basing', desc: 'Markdown decelerating, severe oversold climax bottoming.', color: '#a855f7' },
  { id: '1B', name: 'Neutral Base', stage: 'Stage 1', phase: 'Basing', desc: '30-week MA flattens. Tight consolidation, supply absorption.', color: '#8b5cf6' },
  { id: '1C', name: 'VCP Pre-Breakout', stage: 'Stage 1', phase: 'Basing', desc: 'Volatility coils near ceiling, volume dries up, RS curls to 0.', color: '#6366f1' },
  { id: '2A', name: 'Breakout Ignition', stage: 'Stage 2', phase: 'Advancing', desc: 'Explosive breakout above base on +100% volume. CANSLIM Sweet Spot!', color: '#10b981' },
  { id: '2B', name: '10w MA Reload', stage: 'Stage 2', phase: 'Advancing', desc: 'First low-volume orderly test of 10-week MA. High R/R add point.', color: '#34d399' },
  { id: '2C', name: 'Mature Compounder', stage: 'Stage 2', phase: 'Advancing', desc: 'Bases 2 & 3. Price riding above rising 10w & 30w MAs with high RS.', color: '#059669' },
  { id: '2D', name: 'Extended Climax', stage: 'Stage 2', phase: 'Advancing', desc: 'Base 4/5. Extended >25% above 10w MA. Late-stage climax risk.', color: '#f59e0b' },
  { id: '3A', name: 'Top Churning', stage: 'Stage 3', phase: 'Topping', desc: 'Heavy volume without upside progress. 30w MA begins flattening.', color: '#ec4899' },
  { id: '3B', name: 'Upthrust Trap', stage: 'Stage 3', phase: 'Topping', desc: 'Marginal new high fails swiftly on heavy volume. Retail trap.', color: '#e11d48' },
  { id: '3C', name: 'Breakdown Threat', stage: 'Stage 3', phase: 'Topping', desc: 'Repeated support tests. 30w MA rolls over downward.', color: '#f43f5e' },
  { id: '4A', name: 'Breakdown Ignition', stage: 'Stage 4', phase: 'Declining', desc: 'Decisive break below distribution neckline. Sinking RS.', color: '#b91c1c' },
  { id: '4B', name: 'Bear Snapback', stage: 'Stage 4', phase: 'Declining', desc: 'Low-volume counter-trend bounce into declining 30w MA.', color: '#ef4444' },
  { id: '4C', name: 'Capitulation Cascade', stage: 'Stage 4', phase: 'Declining', desc: 'Persistent lower highs & lows below declining MAs. Strict avoid.', color: '#dc2626' }
];

// Popular Sector & Thematic ETFs for Quick 1-Click Drilldown Switching
const POPULAR_DRILLDOWN_ETFS = [
  'QTUM', 'CIBR', 'IYT', 'SMH', 'XLK', 'XBI', 'URA', 'XLE', 
  'XLF', 'XLI', 'XLY', 'XLP', 'XLU', 'XLV', 'XLB', 'XLC', 
  'KRE', 'ITA', 'BOTZ', 'IGV', 'GDX', 'XME', 'ITB'
];

export default function StageCanslimScreener({
  onInspectDeepChart,
  onInspectMarketProfile,
  onInspectFootprint
} = {}) {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState(null);
  const [selectedFilter, setSelectedFilter] = useState('ALL');
  const [searchTicker, setSearchTicker] = useState('');
  const [scope, setScope] = useState('liquid'); // 'liquid' | 'core38'
  const [liveOverlay, setLiveOverlay] = useState(true);
  const [showInfoGuide, setShowInfoGuide] = useState(false);
  const [showActionDesk, setShowActionDesk] = useState(true);
  const [exportedFeedback, setExportedFeedback] = useState(false);

  // Modal State
  const [activeStock, setActiveStock] = useState(null);
  const [modalLoading, setModalLoading] = useState(false);
  const [modalTab, setModalTab] = useState('CHART'); // 'CHART' | 'LIFECYCLE' | 'PLAYBOOK'
  const [hoveredBar, setHoveredBar] = useState(null);
  const [copiedTicket, setCopiedTicket] = useState(false);
  const [chartTimeframe, setChartTimeframe] = useState('2Y'); // '1Y' | '2Y' | '5Y'
  const [simulatorAccount, setSimulatorAccount] = useState(100000);
  const [simulatorRiskPct, setSimulatorRiskPct] = useState(1.0);
  const [showVcpWaves, setShowVcpWaves] = useState(true);
  const [hoveredWaveIdx, setHoveredWaveIdx] = useState(null);

  // Sector Stage 4-Quadrant Rotation Matrix State
  const [showQuadrantModal, setShowQuadrantModal] = useState(false);
  const [quadrantData, setQuadrantData] = useState(null);
  const [quadrantLoading, setQuadrantLoading] = useState(false);
  const [quadrantError, setQuadrantError] = useState(null);
  const [quadrantLookback, setQuadrantLookback] = useState(10); // 5 | 10 | 15
  const [quadrantMode, setQuadrantMode] = useState('stage'); // 'stage' | 'rrg'
  const [activeSectorFilter, setActiveSectorFilter] = useState('ALL'); // 'ALL' | 'GROWTH' | 'CYCLICAL' | 'DEFENSIVE' | 'SENSITIVE' | 'BENCHMARK'
  const [selectedQuadrantEtf, setSelectedQuadrantEtf] = useState(null);
  const [hoveredQuadrantEtf, setHoveredQuadrantEtf] = useState(null);
  const [isPlayingAnimation, setIsPlayingAnimation] = useState(false);
  const [animationStep, setAnimationStep] = useState(10);
  const [drilldownEtf, setDrilldownEtf] = useState(null); // null = Macro Overview, string = e.g. "QTUM"
  const [drilldownData, setDrilldownData] = useState(null);
  const [drilldownLoading, setDrilldownLoading] = useState(false);
  const [drilldownError, setDrilldownError] = useState(null);

  // Section Scroll Refs for Horizontal Sliders
  const mainGridScrollRef = useRef(null);
  const categoryStripScrollRef = useRef(null);
  const mainTableScrollRef = useRef(null);

  // Fetch ETF & Constituent Stocks Rotation Data
  const loadEtfDrilldown = async (etfSymbol, lookback = quadrantLookback, mode = quadrantMode, force = false) => {
    if (!etfSymbol) return;
    setDrilldownLoading(true);
    setDrilldownError(null);
    try {
      const res = await fetch(`/api/stage_canslim/etf_drilldown?etf=${etfSymbol}&lookback=${lookback}&mode=${mode}&force=${force ? 'true' : 'false'}`);
      if (!res.ok) throw new Error(`HTTP ${res.status}: Failed to load ${etfSymbol} basket constituents`);
      const json = await res.json();
      setDrilldownData(json);
      setDrilldownEtf(etfSymbol);
      setAnimationStep(lookback);
      if (json.sector_etfs && json.sector_etfs.length > 0) {
        setSelectedQuadrantEtf(json.sector_etfs[0].ticker);
      }
    } catch (err) {
      console.error(`Error loading ETF drilldown for ${etfSymbol}:`, err);
      setDrilldownError(err.message);
    } finally {
      setDrilldownLoading(false);
    }
  };

  const handleOpenDrilldown = (etfSymbol) => {
    setActiveSectorFilter('ALL');
    loadEtfDrilldown(etfSymbol, quadrantLookback, quadrantMode);
  };

  const handleBackToMacro = () => {
    setDrilldownEtf(null);
    setDrilldownData(null);
    setActiveSectorFilter('ALL');
    if (quadrantData?.sector_etfs && quadrantData.sector_etfs.length > 0) {
      setSelectedQuadrantEtf(quadrantData.sector_etfs[0].ticker);
    }
  };

  // Active quadrant dataset: drilldown basket if an ETF is selected, otherwise macro sector rotation
  const activeQuadrantData = drilldownEtf ? drilldownData : quadrantData;
  const isDrilldownMode = Boolean(drilldownEtf);

  // Dynamic Real-Time Stage Transition Radar: recalculates live as user scrubs the timeline slider
  const dynamicTransitions = useMemo(() => {
    const currentList = activeQuadrantData?.sector_etfs || [];
    if (!currentList.length) return activeQuadrantData?.stage_transitions || {};

    const s1 = [];
    const s2 = [];
    const s3 = [];
    const s4 = [];

    currentList.forEach((e) => {
      const rawTrail = e.tail || [];
      if (!rawTrail.length) return;
      const idx = Math.min(Math.max(0, animationStep - 1), rawTrail.length - 1);
      const p = rawTrail[idx];
      if (!p) return;
      const x = Number(p.x) || 0;
      const y = Number(p.y) || 0;

      // Stan Weinstein Quadrant mapping:
      // Q1 (Top-Right): X >= 0, Y >= 0 => Stage 2 (Advancing / Markup)
      // Q2 (Bottom-Right): X >= 0, Y < 0 => Stage 3 (Distribution / Topping)
      // Q3 (Bottom-Left): X < 0, Y < 0 => Stage 4 (Declining / Markdown)
      // Q4 (Top-Left): X < 0, Y >= 0 => Stage 1 (Accumulation / Basing)
      if (x >= 0 && y >= 0) {
        s2.push(e.ticker);
      } else if (x >= 0 && y < 0) {
        s3.push(e.ticker);
      } else if (x < 0 && y < 0) {
        s4.push(e.ticker);
      } else {
        s1.push(e.ticker);
      }
    });

    return {
      entering_stage_1: s1,
      entering_stage_2: s2,
      entering_stage_3: s3,
      entering_stage_4: s4
    };
  }, [activeQuadrantData, animationStep]);

  // Fetch Sector Stage 4-Quadrant Rotation Data
  const loadQuadrantData = async (lookback = quadrantLookback, mode = quadrantMode, force = false) => {
    setQuadrantLoading(true);
    setQuadrantError(null);
    try {
      const res = await fetch(`/api/stage_canslim/sector_stage_rotation?lookback=${lookback}&mode=${mode}&force=${force ? 'true' : 'false'}`);
      if (!res.ok) throw new Error(`HTTP ${res.status}: Failed to load Sector Stage Rotation`);
      const json = await res.json();
      setQuadrantData(json);
      setAnimationStep(lookback);
      if (!selectedQuadrantEtf && json.sector_etfs && json.sector_etfs.length > 0) {
        setSelectedQuadrantEtf(json.sector_etfs[0].ticker);
      }
    } catch (err) {
      console.error("Sector Stage Rotation error:", err);
      setQuadrantError(err.message);
    } finally {
      setQuadrantLoading(false);
    }
  };

  // Trajectory arc animation loop
  useEffect(() => {
    let timer = null;
    if (isPlayingAnimation) {
      timer = setInterval(() => {
        setAnimationStep((prev) => {
          if (prev >= quadrantLookback) {
            return 2;
          }
          return prev + 1;
        });
      }, 450);
    }
    return () => {
      if (timer) clearInterval(timer);
    };
  }, [isPlayingAnimation, quadrantLookback]);


  // Fetch summary on load / scope / live toggle
  const loadData = async (force = false, targetScope = scope, targetLive = liveOverlay) => {
    if (force) setRefreshing(true);
    else setLoading(true);
    setError(null);
    try {
      const res = await fetch(`/api/stage_canslim/screener?scope=${targetScope}&live=${targetLive ? 'true' : 'false'}&force=${force ? 'true' : 'false'}`);
      if (!res.ok) throw new Error(`HTTP ${res.status}: Failed to load Stage+CANSLIM screener`);
      const json = await res.json();
      setData(json);
    } catch (err) {
      console.error("Stage+CANSLIM Screener error:", err);
      setError(err.message);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  };

  useEffect(() => {
    loadData(false, scope, liveOverlay);
  }, [scope, liveOverlay]);

  // Open modal for detailed single stock analysis
  const openStockModal = async (ticker) => {
    if (!ticker) return;
    const cleanSym = encodeURIComponent(ticker.trim().toUpperCase());
    setModalLoading(true);
    setModalTab('CHART');
    setHoveredBar(null);
    setCopiedTicket(false);
    setActiveStock({ ticker: ticker.trim().toUpperCase(), loading: true });
    try {
      const res = await fetch(`/api/stage_canslim/stock_analysis?ticker=${cleanSym}`);
      if (!res.ok) throw new Error(`Could not fetch analysis for ${ticker}`);
      const json = await res.json();
      setActiveStock(json);
    } catch (err) {
      console.error(err);
      setActiveStock({ ticker: ticker.trim().toUpperCase(), error: err.message });
    } finally {
      setModalLoading(false);
    }
  };

  const handleDirectSearch = (e) => {
    e.preventDefault();
    if (searchTicker.trim()) {
      openStockModal(searchTicker.trim());
    }
  };

  // Filter stocks
  const filteredStocks = useMemo(() => {
    if (!data || !data.stocks) return [];
    let list = data.stocks;
    if (searchTicker.trim()) {
      const q = searchTicker.trim().toUpperCase();
      list = list.filter(s => s.ticker && s.ticker.toUpperCase().includes(q));
    }
    if (selectedFilter === 'STAGE_2A') {
      return list.filter(s => s.stage_info?.sub_stage === '2A');
    }
    if (selectedFilter === 'STAGE_2B') {
      return list.filter(s => s.stage_info?.sub_stage === '2B');
    }
    if (selectedFilter === 'TRIPLE_GREEN') {
      return list.filter(s => s.triple_tf?.is_triple_green);
    }
    if (selectedFilter === 'SECTOR_TAILWIND') {
      return list.filter(s => s.sector_info?.has_sector_tailwind);
    }
    if (selectedFilter === 'UR_SHAKEOUT') {
      return list.filter(s => s.ur_info?.has_ur_setup);
    }
    if (selectedFilter === 'EPS_ACCEL') {
      return list.filter(s => s.accel_data?.is_dual_accelerating);
    }
    if (selectedFilter === 'VCP_COILS') {
      return list.filter(s => s.vcp_info?.is_vcp);
    }
    if (selectedFilter === 'FORMING_VCP') {
      return list.filter(s => s.vcp_info?.is_forming || s.vcp_info?.is_vcp);
    }
    if (selectedFilter === 'MULTI_ENGINE') {
      return list.filter(s => s.confluence?.is_multi_engine_a_plus);
    }
    if (selectedFilter === 'FRESH_IGNITION') {
      return list.filter(s => s.stage_info?.stage_transition?.is_fresh_ignition || s.stage_info?.sub_stage === '2A');
    }
    if (selectedFilter === 'LIVE_BREAKOUT') {
      return list.filter(s => ['LIVE_BREAKOUT', 'APPROACHING_PIVOT'].includes(s.live_rth?.live_pivot_state));
    }
    if (selectedFilter === 'SAFE_EARNINGS') {
      return list.filter(s => !s.accel_data?.earnings_risk_flag && s.stage_info?.sub_stage?.startsWith('2'));
    }
    if (selectedFilter === 'POCKET_PIVOTS') {
      return list.filter(s => s.pp_info?.has_recent_pocket_pivot);
    }
    if (selectedFilter === 'RS_AHEAD') {
      return list.filter(s => s.rs_alpha?.rs_new_high_ahead);
    }
    if (selectedFilter === 'CANSLIM_A') {
      return list.filter(s => ['A+', 'A'].includes(s.canslim_info?.canslim_grade));
    }
    if (selectedFilter === 'IN_BUY_ZONE') {
      return list.filter(s => s.playbook?.in_buy_zone);
    }
    if (selectedFilter === 'CLIMAX_RISK') {
      return list.filter(s => s.climax_info?.is_climax_risk || s.stage_info?.sub_stage === '2D');
    }
    if (selectedFilter === 'DEFENSIVE') {
      return list.filter(s => s.stage_info?.sub_stage?.startsWith('3') || s.stage_info?.sub_stage?.startsWith('4'));
    }
    return list;
  }, [data, selectedFilter, searchTicker]);

  const distribution = data?.stage_distribution || {};
  const alphas = data?.alpha_counts || {};

  const handleCopyOrderTicket = () => {
    if (!activeStock || !activeStock.playbook) return;
    const pb = activeStock.playbook;
    const ticketText = `=== O'NEIL EXECUTION TICKET: ${activeStock.ticker} ===
Current Price: $${pb.current_price}
Pivot Buy Point: $${pb.pivot_buy_point}
5% Buy Zone: $${pb.buy_zone_min} - $${pb.buy_zone_max}
Stop Loss: $${pb.stop_loss_price} (${pb.stop_loss_pct})
Target 1 (+22%): $${pb.profit_target_1}
Target 2 (+35%): $${pb.profit_target_2}
Scale-In Execution Plan:
  Tier 1 (50%): ${pb.scale_in_ticket?.tier_1?.action}
  Tier 2 (30%): ${pb.scale_in_ticket?.tier_2?.action}
  Tier 3 (20%): ${pb.scale_in_ticket?.tier_3?.action}
Risk Allocation: ${pb.position_sizing?.allocated_capital} (1% max risk basis)`;
    navigator.clipboard.writeText(ticketText);
    setCopiedTicket(true);
    setTimeout(() => setCopiedTicket(false), 2500);
  };

  const handleExportWatchlist = () => {
    const tickers = filteredStocks.map(s => s.ticker).filter(Boolean);
    if (!tickers.length) return;
    const tvList = tickers.join(',');
    try {
      navigator.clipboard.writeText(tvList);
    } catch (_) {}
    const headers = ['Ticker', 'Price', 'Conviction', 'Stage', 'RS_Rating', 'CANSLIM_Grade', 'CANSLIM_Score', 'Pivot', 'Status', 'Sector_ETF', 'Aligned_Engines', 'Q0_EPS', 'Q0_Sales', 'ATR_State'];
    const csvRows = [
      headers.join(','),
      ...filteredStocks.map(s => [
        s.ticker,
        s.live_rth?.active ? s.live_rth.live_price : s.current_price,
        s.trade_council?.master_conviction_score ?? '',
        s.stage_info?.sub_stage ?? '',
        s.rs_rating ?? '',
        s.canslim_info?.canslim_grade ?? '',
        s.canslim_info?.total_canslim_score ?? '',
        s.playbook?.pivot_buy_point ?? '',
        `"${(s.playbook?.status_tag || '').replace(/"/g, '""')}"`,
        s.sector_info?.sector_etf ?? '',
        s.confluence?.aligned_engines ?? 0,
        `"${s.accel_data?.q0_eps_growth || 'N/A'}"`,
        `"${s.canslim_info?.pillars?.C?.details?.sales_growth_yoy || 'N/A'}"`,
        s.atr_extension?.extension_state ?? ''
      ].join(','))
    ];
    const blob = new Blob([csvRows.join('\n')], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `stage_canslim_${scope}_${selectedFilter.toLowerCase()}.csv`;
    a.click();
    URL.revokeObjectURL(url);
    setExportedFeedback(true);
    setTimeout(() => setExportedFeedback(false), 2500);
  };

  const marketRegime = data?.market_regime || null;
  const actionDesk = data?.action_desk || null;

  return (
    <div className="stage-canslim-container">
      {/* Hero Header */}
      <div className="sc-hero">
        <div className="sc-hero-top">
          <div className="sc-title-area">
            <h1>
              <Flame size={32} className="sc-flame-icon" /> 
              Stan Weinstein Stage Analysis & CANSLIM Super-Terminal v3.5 🚀
            </h1>
            <p className="sc-subtitle">
              Granular 12-Sub-Stage Classifier (1A–4C) • True Fundamental Acceleration & IBD RS (1–99) • O&apos;Neil Distribution Day Market Regime • Cross-Engine Institutional Confluence • ATR Risk-Reset Guard
            </p>
          </div>
          <div className="sc-hero-actions">
            {/* Universe Scope Toggle */}
            <div className="sc-scope-switch" title="Switch between ~230+ Top Liquid Leaders and Core 38 Preset">
              <button
                type="button"
                className={`sc-scope-btn ${scope === 'liquid' ? 'active' : ''}`}
                onClick={() => setScope('liquid')}
              >
                Liquid Leaders
              </button>
              <button
                type="button"
                className={`sc-scope-btn ${scope === 'core38' ? 'active' : ''}`}
                onClick={() => setScope('core38')}
              >
                Core 38
              </button>
            </div>

            {/* Live RTH Pivot Overlay Toggle */}
            <button
              type="button"
              className={`sc-live-toggle-btn ${liveOverlay ? 'active' : ''}`}
              onClick={() => setLiveOverlay(v => !v)}
              title="Overlay live RTH snapshot prices & elapsed-time projected RVOL onto breakout pivots"
            >
              <span className={`sc-live-dot ${liveOverlay && data?.live_overlay_active ? 'on' : ''}`} />
              <span>{liveOverlay ? 'Live RTH: ON' : 'EOD Only'}</span>
            </button>

            <button 
              className="sc-quadrant-trigger-btn"
              onClick={() => {
                setShowQuadrantModal(true);
                if (!quadrantData) loadQuadrantData(quadrantLookback, quadrantMode, false);
              }}
              title="Open Stan Weinstein Sector Stage 4-Quadrant Rotation Matrix"
            >
              <Compass size={18} className="sc-quadrant-icon" />
              <span>Sector Stage 4-Quadrant Arc</span>
              <span className="sc-quadrant-pill-badge">RRG Arc</span>
            </button>

            <button
              type="button"
              className="sc-export-btn"
              onClick={handleExportWatchlist}
              title="Download filtered rows as CSV and copy TradingView ticker list"
            >
              <Download size={15} />
              <span>{exportedFeedback ? 'Copied & Saved!' : `Export (${filteredStocks.length})`}</span>
            </button>

            <button
              type="button"
              className={`sc-info-btn ${showInfoGuide ? 'active' : ''}`}
              onClick={() => setShowInfoGuide(v => !v)}
              title="Stage + CANSLIM Methodology & Confluence Guide"
            >
              <Info size={16} />
              <span>Guide</span>
            </button>

            <button 
              className="sc-refresh-btn" 
              onClick={() => loadData(true, scope, liveOverlay)} 
              disabled={refreshing}
            >
              <RefreshCw size={16} className={refreshing ? 'sc-spin' : ''} />
              {refreshing ? 'Scanning Universe...' : 'Refresh Screener'}
            </button>
          </div>
        </div>

        {/* Info Guide Drawer */}
        {showInfoGuide && (
          <div style={{ marginTop: '0.85rem', marginBottom: '0.5rem' }}>
            <TerminalInfoGuide
              title="Stage + CANSLIM v3.5 Institutional Guide"
              accentColor="#10b981"
              tabs={STAGE_CANSLIM_GUIDE_TABS}
              onClose={() => setShowInfoGuide(false)}
            />
          </div>
        )}

        {/* O'Neil Market Direction M & Distribution Day Strip */}
        {marketRegime && (
          <div className="sc-regime-strip" style={{ borderColor: `${marketRegime.regime_color || '#f59e0b'}55` }}>
            <div className="sc-regime-left">
              <span className="sc-regime-pill" style={{ backgroundColor: `${marketRegime.regime_color || '#f59e0b'}22`, color: marketRegime.regime_color || '#f59e0b', borderColor: `${marketRegime.regime_color || '#f59e0b'}66` }}>
                M: {marketRegime.regime_label} ({marketRegime.m_score}/5)
              </span>
              <span className="sc-regime-detail">
                SPY: <strong>{marketRegime.spy_stage}</strong> · {marketRegime.spy_dist_days_25d}d Dist (25d) · {marketRegime.spy_above_50sma ? 'Above 50SMA' : 'Below 50SMA'}
              </span>
              <span className="sc-regime-detail">
                QQQ: <strong>{marketRegime.qqq_stage}</strong> · {marketRegime.qqq_dist_days_25d}d Dist (25d) · {marketRegime.qqq_above_50sma ? 'Above 50SMA' : 'Below 50SMA'}
              </span>
            </div>
            <div className="sc-regime-right">
              <span>Universe: <strong>{data?.total_screened || 0}</strong> ({scope === 'core38' ? 'Core 38' : 'Liquid Leaders'})</span>
              {data?.live_overlay_active && data?.live_timestamp && (
                <span className="sc-live-ts">Live Snapshot: {String(data.live_timestamp).slice(0, 16)}</span>
              )}
              <button
                type="button"
                className="sc-desk-toggle-btn"
                onClick={() => setShowActionDesk(v => !v)}
              >
                {showActionDesk ? <ChevronUp size={14} /> : <ChevronDown size={14} />}
                <span>{showActionDesk ? 'Hide Action Desk' : 'Show Action Desk'}</span>
              </button>
            </div>
          </div>
        )}

        {/* Market Stage Breadth Bar */}
        <div className="sc-breadth-matrix">
          <div className="sc-breadth-card sc-highlight">
            <div className="sc-metric-label">Stage 2 Bullish Breadth</div>
            <div className="sc-metric-val" style={{ color: (data?.stage_2_breadth_pct || 0) >= 50 ? '#10b981' : '#f59e0b' }}>
              {data?.stage_2_breadth_pct || 0}%
            </div>
            <div className="sc-metric-sub">{data?.market_stage_posture || 'Analyzing...'}</div>
          </div>

          <div className="sc-breadth-card">
            <div className="sc-metric-label">Stage 1: Basing</div>
            <div className="sc-metric-val" style={{ color: '#8b5cf6' }}>
              {distribution['Stage 1 (Basing)'] || 0}
            </div>
            <div className="sc-metric-sub">Accumulation & VCP Coils (1A, 1B, 1C)</div>
          </div>

          <div className="sc-breadth-card">
            <div className="sc-metric-label">Stage 2: Advancing</div>
            <div className="sc-metric-val" style={{ color: '#10b981' }}>
              {distribution['Stage 2 (Advancing)'] || 0}
            </div>
            <div className="sc-metric-sub">CANSLIM Sweet Spot (2A, 2B, 2C, 2D)</div>
          </div>

          <div className="sc-breadth-card">
            <div className="sc-metric-label">Stage 3: Topping</div>
            <div className="sc-metric-val" style={{ color: '#ec4899' }}>
              {distribution['Stage 3 (Topping)'] || 0}
            </div>
            <div className="sc-metric-sub">Distribution & Upthrust Traps (3A, 3B, 3C)</div>
          </div>

          <div className="sc-breadth-card">
            <div className="sc-metric-label">Stage 4: Declining</div>
            <div className="sc-metric-val" style={{ color: '#ef4444' }}>
              {distribution['Stage 4 (Declining)'] || 0}
            </div>
            <div className="sc-metric-sub">Markdown & Capitulation (4A, 4B, 4C)</div>
          </div>
        </div>
      </div>

      {/* Collapsible Executive Action Desk */}
      {showActionDesk && actionDesk && !loading && (
        <div className="sc-action-desk-grid">
          <div className="sc-desk-card breakouts">
            <div className="sc-desk-title">🔥 Fresh 2A / Live Breakouts</div>
            <div className="sc-desk-chips">
              {(actionDesk.fresh_breakouts || []).length > 0 ? actionDesk.fresh_breakouts.map(item => (
                <button key={item.ticker} className="sc-desk-chip" onClick={() => openStockModal(item.ticker)}>
                  <strong>{item.ticker}</strong>
                  <span>{item.sub_stage} · RS {item.rs_rating}</span>
                </button>
              )) : <span className="sc-desk-empty">None in clean buy zone right now</span>}
            </div>
          </div>

          <div className="sc-desk-card coils">
            <div className="sc-desk-title">🎯 Imminent Coils (1C / VCP / U&amp;R)</div>
            <div className="sc-desk-chips">
              {(actionDesk.imminent_coils || []).length > 0 ? actionDesk.imminent_coils.map(item => (
                <button key={item.ticker} className="sc-desk-chip" onClick={() => openStockModal(item.ticker)}>
                  <strong>{item.ticker}</strong>
                  <span>${item.pivot} · {item.sub_stage}</span>
                </button>
              )) : <span className="sc-desk-empty">No tight coils within 8% of pivot</span>}
            </div>
          </div>

          <div className="sc-desk-card confluence">
            <div className="sc-desk-title">⚡ Multi-Engine A+ Confluence (3+ Engines)</div>
            <div className="sc-desk-chips">
              {(actionDesk.multi_engine_leaders || []).length > 0 ? actionDesk.multi_engine_leaders.map(item => (
                <button key={item.ticker} className="sc-desk-chip" onClick={() => openStockModal(item.ticker)}>
                  <strong>{item.ticker}</strong>
                  <span>{item.aligned_engines} Eng · {item.conviction?.toFixed(0)}</span>
                </button>
              )) : <span className="sc-desk-empty">No 3+ engine leaders in Stage 2</span>}
            </div>
          </div>

          <div className="sc-desk-card warnings">
            <div className="sc-desk-title">⚠️ Climax / Extended / Topping Guard</div>
            <div className="sc-desk-chips">
              {(actionDesk.exit_warnings || []).length > 0 ? actionDesk.exit_warnings.map(item => (
                <button key={item.ticker} className="sc-desk-chip warn" onClick={() => openStockModal(item.ticker)}>
                  <strong>{item.ticker}</strong>
                  <span>{item.atr_state === 'OVEREXTENDED' ? '>3.5 ATR' : item.sub_stage}</span>
                </button>
              )) : <span className="sc-desk-empty">No climax exhaustion flags</span>}
            </div>
          </div>
        </div>
      )}

      {/* Controls Bar & Ticker Search */}
      <div className="sc-controls-bar">
        <div className="sc-filter-pills">
          <button 
            className={`sc-pill ${selectedFilter === 'ALL' ? 'active' : ''}`}
            onClick={() => setSelectedFilter('ALL')}
          >
            All Screened ({data?.stocks?.length || 0})
          </button>
          <button 
            className={`sc-pill ${selectedFilter === 'STAGE_2A' ? 'active' : ''}`}
            onClick={() => setSelectedFilter('STAGE_2A')}
          >
            🔥 Stage 2A: Breakout Ignition
          </button>
          <button 
            className={`sc-pill ${selectedFilter === 'STAGE_2B' ? 'active' : ''}`}
            onClick={() => setSelectedFilter('STAGE_2B')}
          >
            🎯 Stage 2B: 10w MA Reload
          </button>
          <button 
            className={`sc-pill ${selectedFilter === 'TRIPLE_GREEN' ? 'active' : ''}`}
            onClick={() => setSelectedFilter('TRIPLE_GREEN')}
          >
            🟢 Triple Green Stage 2 ({alphas.triple_green || 0})
          </button>
          <button 
            className={`sc-pill ${selectedFilter === 'SECTOR_TAILWIND' ? 'active' : ''}`}
            onClick={() => setSelectedFilter('SECTOR_TAILWIND')}
          >
            🚀 Double Stage 2 Tailwind ({alphas.sector_tailwind || 0})
          </button>
          <button 
            className={`sc-pill ${selectedFilter === 'UR_SHAKEOUT' ? 'active' : ''}`}
            onClick={() => setSelectedFilter('UR_SHAKEOUT')}
          >
            ⚡ U&R Shakeout Entry ({alphas.ur_shakeouts || 0})
          </button>
          <button 
            className={`sc-pill ${selectedFilter === 'EPS_ACCEL' ? 'active' : ''}`}
            onClick={() => setSelectedFilter('EPS_ACCEL')}
          >
            ⚡ Dual EPS Accel ({alphas.eps_acceleration || 0})
          </button>
          <button 
            className={`sc-pill ${selectedFilter === 'MULTI_ENGINE' ? 'active' : ''}`}
            onClick={() => setSelectedFilter('MULTI_ENGINE')}
          >
            🔥 Multi-Engine A+ ({alphas.multi_engine_a_plus || 0})
          </button>
          <button 
            className={`sc-pill ${selectedFilter === 'FRESH_IGNITION' ? 'active' : ''}`}
            onClick={() => setSelectedFilter('FRESH_IGNITION')}
          >
            🚀 Fresh 2A Ignition ({alphas.fresh_ignition || 0})
          </button>
          <button 
            className={`sc-pill ${selectedFilter === 'FORMING_VCP' ? 'active' : ''}`}
            onClick={() => setSelectedFilter('FORMING_VCP')}
          >
            🌀 VCP + Forming ({(alphas.vcp_coils || 0) + (alphas.forming_vcp || 0)})
          </button>
          <button 
            className={`sc-pill ${selectedFilter === 'LIVE_BREAKOUT' ? 'active' : ''}`}
            onClick={() => setSelectedFilter('LIVE_BREAKOUT')}
          >
            ⚡ Live RTH Pivots ({alphas.live_breakouts || 0})
          </button>
          <button 
            className={`sc-pill ${selectedFilter === 'SAFE_EARNINGS' ? 'active' : ''}`}
            onClick={() => setSelectedFilter('SAFE_EARNINGS')}
          >
            🛡️ Stage 2 (No Earn ≤7d)
          </button>
          <button 
            className={`sc-pill ${selectedFilter === 'VCP_COILS' ? 'active' : ''}`}
            onClick={() => setSelectedFilter('VCP_COILS')}
          >
            ⚡ Tight VCP Coils ({alphas.vcp_coils || 0})
          </button>
          <button 
            className={`sc-pill ${selectedFilter === 'POCKET_PIVOTS' ? 'active' : ''}`}
            onClick={() => setSelectedFilter('POCKET_PIVOTS')}
          >
            🟣 Pocket Pivots Active ({alphas.pocket_pivots || 0})
          </button>
          <button 
            className={`sc-pill ${selectedFilter === 'RS_AHEAD' ? 'active' : ''}`}
            onClick={() => setSelectedFilter('RS_AHEAD')}
          >
            🌟 RS Ahead of Price ({alphas.rs_new_high_ahead || 0})
          </button>
          <button 
            className={`sc-pill ${selectedFilter === 'CANSLIM_A' ? 'active' : ''}`}
            onClick={() => setSelectedFilter('CANSLIM_A')}
          >
            🏆 CANSLIM Grade A+ / A
          </button>
          <button 
            className={`sc-pill ${selectedFilter === 'IN_BUY_ZONE' ? 'active' : ''}`}
            onClick={() => setSelectedFilter('IN_BUY_ZONE')}
          >
            🟢 In 5% Buy Zone
          </button>
          <button 
            className={`sc-pill ${selectedFilter === 'CLIMAX_RISK' ? 'active' : ''}`}
            onClick={() => setSelectedFilter('CLIMAX_RISK')}
          >
            ⚠️ Climax Risk ({alphas.climax_risk || 0})
          </button>
          <button 
            className={`sc-pill ${selectedFilter === 'DEFENSIVE' ? 'active' : ''}`}
            onClick={() => setSelectedFilter('DEFENSIVE')}
          >
            🛑 Stage 3 & 4 (Avoid)
          </button>
        </div>

        <form onSubmit={handleDirectSearch} className="sc-search-form">
          <input 
            type="text" 
            placeholder="Deep Ticker Analysis (e.g. NVDA, AMD, PLTR)..."
            value={searchTicker}
            onChange={(e) => setSearchTicker(e.target.value)}
            className="sc-search-input"
          />
          <button type="submit" className="sc-search-btn">
            <Search size={16} /> Inspect
          </button>
        </form>
      </div>

      {/* Main Table */}
      {loading ? (
        <div className="sc-loading-state">
          <Flame size={48} className="sc-flame-icon sc-spin" />
          <p>Running Weinstein 12-Sub-Stage & O'Neil CANSLIM v2.0 Engine...</p>
        </div>
      ) : error ? (
        <div className="sc-error-state">
          <AlertCircle size={32} color="#ef4444" />
          <p>{error}</p>
        </div>
      ) : (
        <>
          <div className="sc-table-wrapper" ref={mainTableScrollRef}>
          <table className="sc-table">
            <thead>
              <tr>
                <th>Ticker & Price</th>
                <th>Master Conviction</th>
                <th>12-Sub-Stage & Duration</th>
                <th>Sector & Confluence</th>
                <th>Mansfield RS & Divergence</th>
                <th>VCP Contractions & VDU</th>
                <th>Pocket Pivots & Dist</th>
                <th>CANSLIM Score</th>
                <th>Base Pattern & Ladder</th>
                <th>Pivot Buy Point & Zone</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              {filteredStocks.map((stock) => {
                const stage = stock.stage_info || {};
                const vcp = stock.vcp_info || {};
                const pp = stock.pp_info || {};
                const rsAlpha = stock.rs_alpha || {};
                const canslim = stock.canslim_info || {};
                const playbook = stock.playbook || {};
                const council = stock.trade_council || {};
                const sector = stock.sector_info || {};
                const tripleTf = stock.triple_tf || {};
                const ur = stock.ur_info || {};
                const conf = stock.confluence || {};
                const atrExt = stock.atr_extension || {};
                const liveRth = stock.live_rth || {};
                const accel = stock.accel_data || {};
                const stageTrans = stage.stage_transition || {};
                const callWallWarn = conf.options_gex?.overhead_wall_warning;

                return (
                  <tr 
                    key={stock.ticker} 
                    className="sc-row"
                    onClick={() => openStockModal(stock.ticker)}
                  >
                    <td>
                      <div className="sc-ticker-cell">
                        <div className="sc-ticker-top-row">
                          <span className="sc-ticker-symbol">{stock.ticker}</span>
                          {stock.rs_rating != null && (
                            <span className={`sc-rs-rank-chip ${stock.rs_rating >= 80 ? 'elite' : ''}`} title="Cross-Sectional IBD-Style RS Rating (1-99)">
                              RS {stock.rs_rating}
                            </span>
                          )}
                        </div>
                        <span className="sc-ticker-price">
                          ${(liveRth.active ? liveRth.live_price : stock.current_price)?.toFixed(2)}
                        </span>
                        {liveRth.active && liveRth.live_pivot_state === 'LIVE_BREAKOUT' && (
                          <span className="sc-live-bo-badge">🔥 LIVE BO ({liveRth.projected_rvol}x RV)</span>
                        )}
                        {liveRth.active && liveRth.live_pivot_state === 'APPROACHING_PIVOT' && (
                          <span className="sc-live-near-badge">⚡ NEAR PIVOT ({liveRth.live_dist_to_pivot_pct}%)</span>
                        )}
                        {accel.earnings_risk_flag && (
                          <span className="sc-earn-warn-badge">⚠️ EARN {accel.days_to_earnings}d</span>
                        )}
                      </div>
                    </td>

                    <td>
                      <div className="sc-conviction-cell">
                        <div className="sc-conviction-score-wrap">
                          <span className="sc-conviction-val" style={{ color: council.tier_color || '#10b981' }}>
                            {council.master_conviction_score || 0}
                          </span>
                          <span className="sc-conviction-max">/100</span>
                        </div>
                        <span className="sc-conviction-badge" style={{ backgroundColor: `${council.tier_color || '#10b981'}22`, color: council.tier_color || '#10b981', borderColor: council.tier_color || '#10b981' }}>
                          {council.tier || 'CONVICTION B'}
                        </span>
                        {(conf.badges || []).length > 0 && (
                          <div className="sc-conf-strip">
                            {conf.badges.slice(0, 4).map((b, bi) => (
                              <span key={bi} className={`sc-conf-mini ${b.tone || 'neutral'}`}>{b.label}</span>
                            ))}
                          </div>
                        )}
                      </div>
                    </td>

                    <td>
                      <div className="sc-stage-cell">
                        <div className="sc-stage-badge" style={{ backgroundColor: `${stage.status_color || '#10b981'}22`, borderColor: stage.status_color || '#10b981', color: stage.status_color || '#10b981' }}>
                          <span className="sc-stage-id">{stage.sub_stage || '2A'}</span>
                          <span className="sc-stage-desc">{stage.sub_stage_name || 'Stage 2A: Breakout Ignition'}</span>
                        </div>
                        <div className="sc-stage-meta-line">
                          <span className="sc-regime-duration">Duration: {stage.regime_duration_weeks || 1}w</span>
                          {stageTrans.changed && (
                            <span className={`sc-transition-chip ${stageTrans.is_fresh_ignition ? 'bull' : (stageTrans.is_topping_warning || stageTrans.is_breakdown ? 'warn' : 'info')}`}>
                              {stageTrans.transition_label}
                            </span>
                          )}
                        </div>
                      </div>
                    </td>

                    <td>
                      <div className="sc-sector-confluence-cell">
                        <div className="sc-sec-etf-line">
                          <span className="sc-sec-etf-tag">{sector.sector_etf || 'SPY'}</span>
                          {sector.has_sector_tailwind ? (
                            <span className="sc-tailwind-pill">🚀 TAILWIND</span>
                          ) : (
                            <span className="sc-neutral-pill">{sector.sector_stage || 'Stage 2'}</span>
                          )}
                        </div>
                        <div className="sc-sec-sub-badges">
                          {tripleTf.is_triple_green && (
                            <span className="sc-micro-badge triple-green">🟢 3-GREEN</span>
                          )}
                          {ur.has_ur_setup && (
                            <span className="sc-micro-badge ur-shakeout">⚡ U&R</span>
                          )}
                        </div>
                      </div>
                    </td>

                    <td>
                      <div className="sc-rs-cell">
                        <span className={`sc-rs-badge ${stage.mansfield_rs >= 0 ? 'bullish' : 'bearish'}`}>
                          {stage.mansfield_rs >= 0 ? `+${stage.mansfield_rs?.toFixed(1)}%` : `${stage.mansfield_rs?.toFixed(1)}%`}
                        </span>
                        {rsAlpha.rs_new_high_ahead ? (
                          <span className="sc-alpha-badge">🌟 RS AHEAD OF PRICE</span>
                        ) : (
                          <span className="sc-rs-sub">
                            {stage.mansfield_rs >= 0 ? 'Outperforming SPY' : 'Underperforming SPY'}
                          </span>
                        )}
                      </div>
                    </td>

                    <td>
                      <div className="sc-vcp-cell">
                        {vcp.is_vcp ? (
                          <span className="sc-vcp-badge active">
                            ⚡ {vcp.contractions_count}T VCP ({vcp.contraction_depths?.slice(0, 3).join('%→')}%)
                          </span>
                        ) : vcp.is_forming ? (
                          <span className="sc-vcp-badge forming">
                            🌀 Forming {vcp.contractions_count}T ({vcp.contraction_depths?.slice(0, 2).join('%→')}%)
                          </span>
                        ) : (
                          <span className="sc-vcp-badge neutral">
                            {vcp.contractions_count > 0 ? `${vcp.contractions_count} Waves` : 'Base Building'}
                          </span>
                        )}
                        <span className="sc-vdu-text">
                          VDU: <strong>{intVal(vcp.vdu_ratio * 100)}%</strong> of 50d avg
                        </span>
                      </div>
                    </td>

                    <td>
                      <div className="sc-pp-cell">
                        {pp.has_recent_pocket_pivot ? (
                          <span className="sc-pp-badge">
                            🟣 {pp.pocket_pivot_count_20d} Pocket Pivot{pp.pocket_pivot_count_20d > 1 ? 's' : ''}
                          </span>
                        ) : (
                          <span className="sc-pp-none">0 Pocket Pivots</span>
                        )}
                        <span className="sc-dist-days" style={{ color: pp.distribution_days_25d >= 5 ? '#ef4444' : '#94a3b8' }}>
                          Dist Days: {pp.distribution_days_25d}
                        </span>
                      </div>
                    </td>

                    <td>
                      <div className="sc-canslim-cell">
                        <span className={`sc-grade-badge grade-${canslim.canslim_grade}`}>
                          {canslim.canslim_grade}
                        </span>
                        <span className="sc-score-bar-text">{canslim.total_canslim_score}/100</span>
                        <span className="sc-fund-micro">
                          EPS {accel.q0_eps_growth || 'N/A'} · Sales {canslim.pillars?.C?.details?.sales_growth_yoy || 'N/A'}
                        </span>
                      </div>
                    </td>

                    <td>
                      <div className="sc-base-cell">
                        <span className="sc-base-tag">{stock.base_ladder_desc || `Base ${stock.base_count}`}</span>
                        <span className="sc-base-name">{stock.base_pattern_desc}</span>
                      </div>
                    </td>

                    <td>
                      <div className="sc-pivot-cell">
                        <div className="sc-pivot-val">${playbook.pivot_buy_point?.toFixed(2)}</div>
                        <span className={`sc-pivot-tag ${playbook.in_buy_zone ? 'in-zone' : 'out-zone'}`}>
                          {playbook.status_tag}
                        </span>
                        {atrExt.extension_state === 'OVEREXTENDED' && (
                          <span className="sc-atr-ext-chip warn">⚠️ +{atrExt.atr_above_ema21} ATR Ext</span>
                        )}
                        {callWallWarn && (
                          <span className="sc-atr-ext-chip wall">🧱 CW +{conf.options_gex.pct_to_call_wall}%</span>
                        )}
                      </div>
                    </td>

                    <td>
                      <div className="sc-actions-col">
                        <button 
                          className="sc-analyze-btn"
                          onClick={(e) => {
                            e.stopPropagation();
                            openStockModal(stock.ticker);
                          }}
                        >
                          Terminal <ChevronRight size={14} />
                        </button>
                        {(onInspectDeepChart || onInspectMarketProfile || onInspectFootprint) && (
                          <div className="sc-deeplink-row" onClick={(e) => e.stopPropagation()}>
                            {onInspectDeepChart && (
                              <button type="button" className="sc-dl-btn" title="Open in Deep Chart" onClick={() => onInspectDeepChart(stock.ticker)}>Chart</button>
                            )}
                            {onInspectMarketProfile && (
                              <button type="button" className="sc-dl-btn" title="Open in Market Profile" onClick={() => onInspectMarketProfile(stock.ticker)}>MP</button>
                            )}
                            {onInspectFootprint && (
                              <button type="button" className="sc-dl-btn" title="Open in Footprint Order-Flow" onClick={() => onInspectFootprint(stock.ticker)}>FP</button>
                            )}
                          </div>
                        )}
                      </div>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
          {/* Horizontal Slider directly under CANSLIM Screener Table */}
          <SectionHorizontalSlider targetRef={mainTableScrollRef} label="CANSLIM Screener Table Columns" step={260} />
        </>
      )}

      {/* Deep Analysis Modal */}
      {activeStock && (
        <div className="sc-modal-overlay" onClick={() => setActiveStock(null)}>
          <div className="sc-modal-content" onClick={(e) => e.stopPropagation()}>
            {modalLoading ? (
              <div className="sc-modal-loading">
                <Flame size={40} className="sc-flame-icon sc-spin" />
                <p>Generating Stage & CANSLIM Deep Dossier for {activeStock.ticker}...</p>
              </div>
            ) : activeStock.error ? (
              <div className="sc-modal-error">
                <AlertCircle size={36} color="#ef4444" />
                <p>{activeStock.error}</p>
                <button onClick={() => setActiveStock(null)} className="sc-btn-close">Close</button>
              </div>
            ) : (
              <>
                {/* Modal Header */}
                <div className="sc-modal-header">
                  <div className="sc-mheader-left">
                    <div className="sc-mheader-title">
                      <h2>{activeStock.ticker}</h2>
                      <span className="sc-mheader-price">${activeStock.current_price?.toFixed(2)}</span>
                    </div>

                    <div className="sc-mheader-badges">
                      <span className="sc-stage-badge" style={{ backgroundColor: `${activeStock.stage_info?.status_color || '#10b981'}22`, borderColor: activeStock.stage_info?.status_color || '#10b981', color: activeStock.stage_info?.status_color || '#10b981' }}>
                        {activeStock.stage_info?.sub_stage_name}
                      </span>
                      {activeStock.stage_info?.ma10_test_label === 'UNDERNEATH_RESISTANCE' && (
                        <span className="sc-ma10-warn-pill">
                          ⚠️ 10w MA Overhead Resistance (Testing from Underneath)
                        </span>
                      )}
                      {activeStock.stage_info?.sub_stage === '2B' && activeStock.stage_info?.ma10_test_label === 'UPSIDE_SUPPORT' && (
                        <span className="sc-ma10-support-pill">
                          🟢 10w MA Support (Orderly Bounce from Above)
                        </span>
                      )}
                      <span className={`sc-grade-badge grade-${activeStock.canslim_info?.canslim_grade}`}>
                        CANSLIM {activeStock.canslim_info?.canslim_grade} ({activeStock.canslim_info?.total_canslim_score} pts)
                      </span>
                      <span className="sc-composite-pill">
                        Composite: {activeStock.synergy?.composite_score}/100
                      </span>
                      {activeStock.rs_alpha?.rs_new_high_ahead && (
                        <span className="sc-alpha-pill">🌟 RS NEW HIGH AHEAD OF PRICE</span>
                      )}
                      {activeStock.climax_info?.is_climax_risk && (
                        <span className="sc-climax-pill">⚠️ CLIMAX EXHAUSTION TOP</span>
                      )}
                    </div>
                  </div>

                  <div className="sc-mheader-right">
                    {onInspectDeepChart && (
                      <button type="button" className="sc-modal-dl-btn" onClick={() => { setActiveStock(null); onInspectDeepChart(activeStock.ticker); }}>
                        📈 Deep Chart
                      </button>
                    )}
                    {onInspectMarketProfile && (
                      <button type="button" className="sc-modal-dl-btn" onClick={() => { setActiveStock(null); onInspectMarketProfile(activeStock.ticker); }}>
                        📊 Market Profile
                      </button>
                    )}
                    {onInspectFootprint && (
                      <button type="button" className="sc-modal-dl-btn" onClick={() => { setActiveStock(null); onInspectFootprint(activeStock.ticker); }}>
                        👣 Footprint
                      </button>
                    )}
                    <button className="sc-close-btn" onClick={() => setActiveStock(null)}>
                      <X size={20} />
                    </button>
                  </div>
                </div>

                {/* Modal Sub-Tabs */}
                <div className="sc-modal-tabs">
                  <button 
                    className={`sc-mtab ${modalTab === 'CHART' ? 'active' : ''}`}
                    onClick={() => setModalTab('CHART')}
                  >
                    <BarChart2 size={16} /> 📊 Dual-Pane Stage, Pocket Pivots & RS Chart
                  </button>
                  <button 
                    className={`sc-mtab ${modalTab === 'LIFECYCLE' ? 'active' : ''}`}
                    onClick={() => setModalTab('LIFECYCLE')}
                  >
                    <Layers size={16} /> 🌀 12-Stage Visual Lifecycle & Verification Rules
                  </button>
                  <button 
                    className={`sc-mtab ${modalTab === 'PLAYBOOK' ? 'active' : ''}`}
                    onClick={() => setModalTab('PLAYBOOK')}
                  >
                    <Award size={16} /> 🏆 CANSLIM Scorecard & O'Neil Order Ticket
                  </button>
                </div>

                {/* Modal Body */}
                <div className="sc-modal-body">
                  {/* TAB 1: DUAL-PANE CHART */}
                  {modalTab === 'CHART' && (
                    <div className="sc-chart-pane">
                      <div className="sc-chart-topbar">
                        <div className="sc-chart-legend">
                          <span className="sc-legend-item"><span className="sc-legend-dot ma10-dot"></span> 10-Week MA (50-Day Line): ${activeStock.stage_info?.ma10_weekly}</span>
                          <span className="sc-legend-item"><span className="sc-legend-dot ma30-dot"></span> 30-Week MA (Stan Weinstein Line): ${activeStock.stage_info?.ma30_weekly}</span>
                          <span className="sc-legend-item"><span className="sc-legend-dot pivot-dot"></span> Base Pivot: ${activeStock.playbook?.pivot_buy_point}</span>
                          <span className="sc-legend-item"><span className="sc-legend-dot buyzone-dot"></span> 5% Buy Zone: [${activeStock.playbook?.buy_zone_min} - ${activeStock.playbook?.buy_zone_max}]</span>
                          <span className="sc-legend-item"><span className="sc-legend-dot pp-dot"></span> 🟣 Institutional Pocket Pivot</span>
                          <span className="sc-legend-item"><span className="sc-legend-dot" style={{ background: '#a855f7' }}></span> ⚡ VCP Contraction Waves</span>
                        </div>
                        
                        <div className="sc-tf-selector">
                          <span className="sc-tf-label">Cycle Horizon:</span>
                          <button 
                            className={`sc-tf-btn ${chartTimeframe === '6M' ? 'active' : ''}`}
                            onClick={() => setChartTimeframe('6M')}
                            title="Zoom in on Base Consolidation and VCP Contractions"
                          >
                            6M (Base / VCP)
                          </button>
                          <button 
                            className={`sc-tf-btn ${chartTimeframe === '1Y' ? 'active' : ''}`}
                            onClick={() => setChartTimeframe('1Y')}
                          >
                            1Y (52w)
                          </button>
                          <button 
                            className={`sc-tf-btn ${chartTimeframe === '2Y' ? 'active' : ''}`}
                            onClick={() => setChartTimeframe('2Y')}
                          >
                            2Y (Tactical)
                          </button>
                          <button 
                            className={`sc-tf-btn ${chartTimeframe === '5Y' ? 'active' : ''}`}
                            onClick={() => setChartTimeframe('5Y')}
                          >
                            5Y (Full Stage Cycle)
                          </button>

                          <button 
                            className={`sc-tf-btn ${showVcpWaves ? 'active' : ''}`}
                            style={{ 
                              borderColor: showVcpWaves ? '#a855f7' : undefined, 
                              color: showVcpWaves ? '#c084fc' : undefined, 
                              background: showVcpWaves ? 'rgba(168, 85, 247, 0.2)' : undefined 
                            }}
                            onClick={() => setShowVcpWaves(!showVcpWaves)}
                            title="Toggle VCP Contraction Waves on Chart"
                          >
                            ⚡ VCP Waves: {showVcpWaves ? 'ON' : 'OFF'}
                          </button>
                        </div>

                        {hoveredBar && (
                          <div className="sc-hover-tooltip">
                            <span>Date: <strong>{hoveredBar.date}</strong></span>
                            <span>O: {hoveredBar.open}</span>
                            <span>H: {hoveredBar.high}</span>
                            <span>L: {hoveredBar.low}</span>
                            <span>C: <strong>{hoveredBar.close}</strong></span>
                            <span>RS: <strong style={{ color: hoveredBar.mansfield_rs >= 0 ? '#10b981' : '#ef4444' }}>{hoveredBar.mansfield_rs > 0 ? `+${hoveredBar.mansfield_rs}%` : `${hoveredBar.mansfield_rs}%`}</strong></span>
                            {hoveredBar.is_pocket_pivot && (
                              <span style={{ color: '#c084fc', fontWeight: 'bold' }}>🟣 POCKET PIVOT</span>
                            )}
                          </div>
                        )}
                      </div>

                      {/* Institutional Mark Minervini VCP Wave Sequence Strip */}
                      {showVcpWaves && activeStock.vcp_info?.waves_detail?.length > 0 && (
                        <div className="sc-vcp-sequence-bar">
                          <div className="sc-vcp-bar-header">
                            <span className="sc-vcp-head-title">⚡ MARK MINERVINI VOLATILITY CONTRACTION (VCP) ENGINE</span>
                            <span className={`sc-vcp-status-tag ${activeStock.vcp_info.is_vcp ? 'pass' : (activeStock.vcp_info.is_forming ? 'warning' : 'fail')}`}>
                              {activeStock.vcp_info.is_vcp 
                                ? `✓ Certified Minervini VCP (-${Math.round(activeStock.vcp_info.total_dampening_pct || 0)}% Vol Dampened)`
                                : activeStock.vcp_info.is_forming
                                  ? `⏳ Forming Base (${Math.round(activeStock.vcp_info.total_dampening_pct || 0)}% Dampened - Waiting for Tight Pivot)`
                                  : `⚠️ Disqualified: ${activeStock.vcp_info.lower_low_breaches?.[0] || 'VCP Breach'}`}
                            </span>
                            <span className={`sc-vcp-vdu-tag ${activeStock.vcp_info.vdu_confirmed ? 'pass' : 'normal'}`}>
                              {activeStock.vcp_info.vdu_confirmed 
                                ? `⚡ ${Math.round(activeStock.vcp_info.vdu_ratio * 100)}% Volume Dry-Up (VDU Confirmed)` 
                                : `${Math.round(activeStock.vcp_info.vdu_ratio * 100)}% 50-Day Vol`}
                            </span>
                          </div>

                          {/* Minervini 5-Pillar Checklist Bar */}
                          {activeStock.vcp_info.audit && (
                            <div className="sc-vcp-checklist-bar">
                              <span className={`sc-vcp-check-pill ${(activeStock.vcp_info.audit.nested_inside_t1 && activeStock.vcp_info.audit.nested_inside_prev !== false) ? 'pass' : 'fail'}`}>
                                {(activeStock.vcp_info.audit.nested_inside_t1 && activeStock.vcp_info.audit.nested_inside_prev !== false) ? '✓ Strictly Nested Highs & Lows' : '✗ High/Low Envelope Breach'}
                              </span>
                              <span className={`sc-vcp-check-pill ${activeStock.vcp_info.audit.ascending_floors ? 'pass' : 'fail'}`}>
                                {activeStock.vcp_info.audit.ascending_floors ? '✓ Ascending Higher Lows' : '✗ Lower Low Breach'}
                              </span>
                              <span className={`sc-vcp-check-pill ${activeStock.vcp_info.audit.volatility_dampened ? 'pass' : 'fail'}`}>
                                {activeStock.vcp_info.audit.volatility_dampened ? `✓ Volatility Dampened (-${Math.round(activeStock.vcp_info.total_dampening_pct || 0)}%)` : '✗ Volatility Expanded'}
                              </span>
                              <span className={`sc-vcp-check-pill ${activeStock.vcp_info.audit.final_tightness_pass ? 'pass' : 'warning'}`}>
                                {activeStock.vcp_info.audit.final_tightness_pass 
                                  ? `✓ Tight Terminal Pivot (${activeStock.vcp_info.contraction_depths?.slice(-1)[0]}% ≤ 8.5%)` 
                                  : `⏳ Wide Contraction (${activeStock.vcp_info.contraction_depths?.slice(-1)[0]}% > 8.5%)`}
                              </span>
                              <span className={`sc-vcp-check-pill ${activeStock.vcp_info.audit.vdu_confirmed ? 'pass' : 'normal'}`}>
                                {activeStock.vcp_info.audit.vdu_confirmed ? '✓ Volume Dry-Up (VDU)' : '• 50d Volume Normal'}
                              </span>
                            </div>
                          )}

                          <div className="sc-vcp-cards-row">
                            {activeStock.vcp_info.waves_detail.map((w, idx) => {
                              const isHighBreach = w.is_inside_prev_high === false;
                              const isLowBreach = w.is_inside_prev_low === false || w.is_lower_low;
                              const isBreach = !w.is_nested || isHighBreach || isLowBreach;
                              return (
                                <div 
                                  key={idx} 
                                  className={`sc-vcp-chip ${hoveredWaveIdx === idx ? 'hovered' : ''} ${isBreach ? 'lower-low' : ''}`}
                                  onMouseEnter={() => setHoveredWaveIdx(idx)}
                                  onMouseLeave={() => setHoveredWaveIdx(null)}
                                  style={isBreach ? { borderColor: '#ef4444', background: 'rgba(239, 68, 68, 0.1)' } : undefined}
                                >
                                  <div className="sc-vcp-chip-top">
                                    <span className="sc-vcp-wave-tag">{w.wave} CONTRACTION</span>
                                    <div className="sc-vcp-depth-badges">
                                      <span className="sc-vcp-wave-depth">-{w.depth_pct}%</span>
                                      {idx > 0 && w.dampening_ratio && (
                                        <span className="sc-vcp-dampening-badge" title={`Contraction is ${Math.round(w.dampening_ratio * 100)}% of T${idx}`}>
                                          {Math.round(w.dampening_ratio * 100)}% of T{idx}
                                        </span>
                                      )}
                                    </div>
                                  </div>
                                  <div className="sc-vcp-chip-detail">
                                    <span className="sc-vcp-chip-price">${w.peak_price?.toFixed(2)} ➔ ${w.trough_price?.toFixed(2)}</span>
                                    <span className="sc-vcp-chip-dates">{w.peak_date?.slice(5)} to {w.trough_date?.slice(5)} ({w.days || 7}d)</span>
                                    {isHighBreach ? (
                                      <span style={{ color: '#ef4444', fontSize: '0.62rem', fontWeight: 'bold' }}>⚠️ High Breach (Exceeded Prior Peak)</span>
                                    ) : isLowBreach ? (
                                      <span style={{ color: '#ef4444', fontSize: '0.62rem', fontWeight: 'bold' }}>⚠️ Floor / Lower-Low Breach</span>
                                    ) : !w.is_nested ? (
                                      <span style={{ color: '#ef4444', fontSize: '0.62rem', fontWeight: 'bold' }}>⚠️ Envelope Breach</span>
                                    ) : (
                                      <span style={{ color: '#10b981', fontSize: '0.62rem', fontWeight: 'bold' }}>✓ Strictly Nested</span>
                                    )}
                                  </div>
                                </div>
                              );
                            })}
                          </div>
                        </div>
                      )}

                      {/* SVG Canvas with dynamic timeframe bars & VCP waves */}
                      <StageChartCanvas 
                        chartData={
                          chartTimeframe === '6M'
                            ? (activeStock.chart_data || []).slice(-26)
                            : chartTimeframe === '1Y' 
                              ? (activeStock.chart_data || []).slice(-52) 
                              : chartTimeframe === '2Y' 
                                ? (activeStock.chart_data || []).slice(-104) 
                                : (activeStock.chart_data || [])
                        } 
                        playbook={activeStock.playbook}
                        vcp_info={activeStock.vcp_info}
                        showVcpWaves={showVcpWaves}
                        hoveredWaveIdx={hoveredWaveIdx}
                        setHoveredWaveIdx={setHoveredWaveIdx}
                        onHover={setHoveredBar}
                      />
                    </div>
                  )}

                  {/* TAB 2: 12-STAGE LIFECYCLE CURVE & VERIFICATION RULES */}
                  {modalTab === 'LIFECYCLE' && (
                    <div className="sc-lifecycle-pane">
                      <div className="sc-lifecycle-header">
                        <h3>Stan Weinstein's 4 Stages & 12 Granular Sub-Stages</h3>
                        <p>Institutional accumulation to secular markdown roadmap. Active stock stage is highlighted with glowing halo.</p>
                      </div>

                      {/* Interactive Horizontal 12-Stage Visual Track */}
                      <div className="sc-stages-track">
                        {SUB_STAGES_LIST.map((item) => {
                          const isActive = activeStock.stage_info?.sub_stage === item.id;
                          return (
                            <div 
                              key={item.id} 
                              className={`sc-track-node ${isActive ? 'is-active-stage' : ''}`}
                              style={{ borderColor: item.color }}
                            >
                              <div className="sc-node-badge" style={{ backgroundColor: item.color }}>
                                {item.id}
                              </div>
                              <div className="sc-node-phase">{item.phase}</div>
                              <div className="sc-node-title">{item.name}</div>
                              <div className="sc-node-desc">{item.desc}</div>
                              {isActive && (
                                <div className="sc-active-indicator">
                                  <Flame size={18} className="sc-flame-icon sc-pulse" />
                                  <span>CURRENT REGIME ({activeStock.stage_info?.regime_duration_weeks || 1}w)</span>
                                </div>
                              )}
                            </div>
                          );
                        })}
                      </div>

                      {/* Verification Rules & Institutional Checklist */}
                      <div className="sc-stage-dossier-grid">
                        <div className="sc-dossier-card">
                          <h4>Institutional Stage Verification Checklist</h4>
                          <div className="sc-rules-list">
                            <div className="sc-rule-row">
                              <span>30-Week MA (Stan Weinstein Baseline)</span>
                              <strong>${activeStock.stage_info?.ma30_weekly} ({activeStock.stage_info?.ma30_slope_pct > 0 ? `+${activeStock.stage_info?.ma30_slope_pct}% (Rising)` : `${activeStock.stage_info?.ma30_slope_pct}% (Declining)`})</strong>
                            </div>
                            <div className="sc-rule-row">
                              <span>10-Week MA (50-Day Momentum Line)</span>
                              <strong>${activeStock.stage_info?.ma10_weekly} ({activeStock.stage_info?.ma10_slope_pct > 0 ? `+${activeStock.stage_info?.ma10_slope_pct}% (Rising)` : `${activeStock.stage_info?.ma10_slope_pct}% (Falling)`})</strong>
                            </div>
                            <div className="sc-rule-row">
                              <span>10-Week MA Test Trajectory</span>
                              <strong style={{ color: activeStock.stage_info?.ma10_test_label === 'UNDERNEATH_RESISTANCE' ? '#ef4444' : '#10b981' }}>
                                {activeStock.stage_info?.ma10_test_label === 'UNDERNEATH_RESISTANCE' 
                                  ? `⚠️ Testing from Underneath (${activeStock.stage_info?.weeks_below_ma10}w below MA10 - Resistance)` 
                                  : '✓ Support Bounce from Above'}
                              </strong>
                            </div>
                            <div className="sc-rule-row">
                              <span>Distance from 30-Week MA</span>
                              <strong style={{ color: activeStock.stage_info?.dist_ma30_pct > 0 ? '#10b981' : '#ef4444' }}>
                                {activeStock.stage_info?.dist_ma30_pct > 0 ? `+${activeStock.stage_info?.dist_ma30_pct}%` : `${activeStock.stage_info?.dist_ma30_pct}%`}
                              </strong>
                            </div>
                            <div className="sc-rule-row">
                              <span>Distance from 52-Week High</span>
                              <strong>-{activeStock.stage_info?.pct_from_52w_high}%</strong>
                            </div>
                            <div className="sc-rule-row">
                              <span>VCP Contraction Quality</span>
                              <strong style={{ color: activeStock.vcp_info?.is_vcp ? '#10b981' : '#94a3b8' }}>
                                {activeStock.vcp_info?.description} ({activeStock.vcp_info?.vcp_quality_score} pts)
                              </strong>
                            </div>
                            <div className="sc-rule-row">
                              <span>Pocket Pivots (Last 20 Days)</span>
                              <strong style={{ color: activeStock.pp_info?.has_recent_pocket_pivot ? '#c084fc' : '#94a3b8' }}>
                                {activeStock.pp_info?.pocket_pivot_count_20d} Pocket Pivots Detected
                              </strong>
                            </div>
                            <div className="sc-rule-row">
                              <span>Distribution Sessions (Last 25 Days)</span>
                              <strong style={{ color: activeStock.pp_info?.distribution_days_25d >= 5 ? '#ef4444' : '#10b981' }}>
                                {activeStock.pp_info?.distribution_days_25d} Days ({activeStock.pp_info?.distribution_status})
                              </strong>
                            </div>
                          </div>
                        </div>

                        <div className="sc-dossier-card">
                          <h4>Institutional Behavior & Action</h4>
                          <div className="sc-action-box" style={{ borderColor: activeStock.stage_info?.status_color }}>
                            <div className="sc-action-title">ACTION DIRECTIVE</div>
                            <div className="sc-action-val" style={{ color: activeStock.stage_info?.status_color }}>
                              {activeStock.stage_info?.action_directive}
                            </div>
                          </div>
                          <ul className="sc-char-list">
                            {activeStock.stage_info?.key_characteristics?.map((c, i) => (
                              <li key={i}><Check size={16} color="#10b981" /> {c}</li>
                            ))}
                            {activeStock.climax_info?.exhaustion_flags?.map((f, i) => (
                              <li key={`ex-${i}`} style={{ color: '#f59e0b' }}><AlertTriangle size={16} color="#f59e0b" /> {f}</li>
                            ))}
                          </ul>
                        </div>
                      </div>

                      {/* v3.0 Triple-Timeframe Stage Matrix & Sector Confluence */}
                      <div className="sc-confluence-grid">
                        <div className="sc-confluence-card">
                          <div className="sc-confluence-card-header">
                            <Compass size={18} color="#38bdf8" />
                            <h4>Triple-Timeframe Stage Confluence</h4>
                            {activeStock.triple_tf?.is_triple_green ? (
                              <span className="sc-triple-green-badge">🟢 TRIPLE GREEN STAGE 2</span>
                            ) : (
                              <span className="sc-tf-mixed-badge">{activeStock.triple_tf?.badge || 'Multi-Timeframe Active'}</span>
                            )}
                          </div>
                          <p className="sc-confluence-desc">{activeStock.triple_tf?.confluence_verdict}</p>

                          <div className="sc-timeframes-row">
                            <div className="sc-tf-box">
                              <div className="sc-tf-name">Monthly (Secular)</div>
                              <div className="sc-tf-val" style={{ color: activeStock.triple_tf?.monthly?.status === 'BULLISH' ? '#10b981' : '#f59e0b' }}>
                                {activeStock.triple_tf?.monthly?.stage}
                              </div>
                              <div className="sc-tf-sub">10m MA: ${activeStock.triple_tf?.monthly?.ma10_monthly} • 30m MA: ${activeStock.triple_tf?.monthly?.ma30_monthly}</div>
                            </div>

                            <div className="sc-tf-box">
                              <div className="sc-tf-name">Weekly (Primary)</div>
                              <div className="sc-tf-val" style={{ color: '#10b981' }}>
                                {activeStock.triple_tf?.weekly?.stage}
                              </div>
                              <div className="sc-tf-sub">10w MA: ${activeStock.triple_tf?.weekly?.ma10_weekly} • 30w MA: ${activeStock.triple_tf?.weekly?.ma30_weekly}</div>
                            </div>

                            <div className="sc-tf-box">
                              <div className="sc-tf-name">Daily (Tactical)</div>
                              <div className="sc-tf-val" style={{ color: activeStock.triple_tf?.daily?.status === 'BULLISH' ? '#10b981' : '#f59e0b' }}>
                                {activeStock.triple_tf?.daily?.status} ({activeStock.triple_tf?.daily?.trend_template_passed ? 'Minervini Template Pass' : 'Tactical Base'})
                              </div>
                              <div className="sc-tf-sub">SMA50: ${activeStock.triple_tf?.daily?.sma50} • SMA200: ${activeStock.triple_tf?.daily?.sma200}</div>
                            </div>
                          </div>
                        </div>

                        <div className="sc-confluence-card">
                          <div className="sc-confluence-card-header">
                            <Activity size={18} color="#10b981" />
                            <h4>Sector & Order Flow Confluence</h4>
                            {activeStock.sector_info?.has_sector_tailwind && (
                              <span className="sc-tailwind-badge">🚀 DOUBLE STAGE 2 TAILWIND</span>
                            )}
                          </div>
                          <div className="sc-sec-flow-body">
                            <div className="sc-sec-info-line">
                              <span>Industry / Sector ETF:</span>
                              <strong>{activeStock.sector_info?.sector_etf} ({activeStock.sector_info?.industry_name})</strong>
                            </div>
                            <div className="sc-sec-info-line">
                              <span>Sector Stage Status:</span>
                              <strong style={{ color: '#10b981' }}>{activeStock.sector_info?.sector_stage}</strong>
                            </div>
                            <div className="sc-sec-info-line">
                              <span>Order Flow A/D Grade:</span>
                              <strong className={`sc-grade-badge grade-${activeStock.ad_info?.ad_rating || 'B'}`}>
                                Grade {activeStock.ad_info?.ad_rating} ({activeStock.ad_info?.ad_label})
                              </strong>
                            </div>
                            <div className="sc-sec-info-line">
                              <span>Volume Spread (VSA):</span>
                              <strong style={{ color: activeStock.ad_info?.is_squat_warning ? '#f59e0b' : '#38bdf8' }}>
                                {activeStock.ad_info?.vsa_signal}
                              </strong>
                            </div>
                          </div>
                        </div>
                      </div>
                    </div>
                  )}

                  {/* TAB 3: CANSLIM SCORECARD & O'NEIL SCALE-IN ORDER TICKET */}
                  {modalTab === 'PLAYBOOK' && (
                    <div className="sc-playbook-pane">
                      {/* Cross-Engine Institutional Confluence + ATR Extension & Earnings Guard */}
                      <div className="sc-institutional-guards-row">
                        <div className="sc-guard-card">
                          <div className="sc-guard-title">⚡ Cross-Engine Institutional Confluence ({activeStock.confluence?.aligned_engines || 0}/{activeStock.confluence?.total_engines_present || 0})</div>
                          <div className="sc-guard-badges">
                            {(activeStock.confluence?.badges || []).length > 0 ? activeStock.confluence.badges.map((b, i) => (
                              <span key={i} className={`sc-conf-mini ${b.tone || 'neutral'}`}>{b.label}</span>
                            )) : <span className="sc-desk-empty">No cross-engine telemetry cached for {activeStock.ticker}</span>}
                          </div>
                          {activeStock.confluence?.options_gex?.call_wall && (
                            <div className="sc-guard-sub">
                              Call Wall: <strong>${activeStock.confluence.options_gex.call_wall}</strong> ({activeStock.confluence.options_gex.pct_to_call_wall > 0 ? `+${activeStock.confluence.options_gex.pct_to_call_wall}%` : `${activeStock.confluence.options_gex.pct_to_call_wall}%`})
                              {activeStock.confluence.options_gex.put_wall && <> · Put Wall: <strong>${activeStock.confluence.options_gex.put_wall}</strong></>}
                            </div>
                          )}
                        </div>

                        <div className="sc-guard-card">
                          <div className="sc-guard-title">🛡️ ATR Extension &amp; Earnings Catalyst Guard</div>
                          <div className="sc-guard-metrics">
                            <span className={`sc-atr-ext-chip ${activeStock.atr_extension?.extension_state === 'OVEREXTENDED' ? 'warn' : 'ok'}`}>
                              {activeStock.atr_extension?.extension_state || 'OPTIMAL'} ({activeStock.atr_extension?.atr_above_ema21 ?? 0} ATR vs 21EMA)
                            </span>
                            {activeStock.accel_data?.next_earnings_date && (
                              <span className={`sc-atr-ext-chip ${activeStock.accel_data?.earnings_risk_flag ? 'warn' : 'ok'}`}>
                                Earnings: {activeStock.accel_data.next_earnings_date} ({activeStock.accel_data.days_to_earnings}d)
                              </span>
                            )}
                          </div>
                          <div className="sc-guard-sub">{activeStock.atr_extension?.risk_reset_guidance}</div>
                        </div>
                      </div>

                      {/* CANSLIM 7 Pillars Grid */}
                      <div className="sc-canslim-grid-header">
                        <h3>William J. O'Neil CANSLIM 7-Pillar Scorecard</h3>
                        <div className="sc-total-canslim-badge">
                          <span>Total Score:</span>
                          <strong>{activeStock.canslim_info?.total_canslim_score} / 100</strong>
                          <span className={`sc-grade-badge grade-${activeStock.canslim_info?.canslim_grade}`}>
                            {activeStock.canslim_info?.canslim_grade}
                          </span>
                        </div>
                      </div>

                      <div className="sc-pillars-grid">
                        {Object.entries(activeStock.canslim_info?.pillars || {}).map(([key, pillar]) => (
                          <div key={key} className="sc-pillar-card">
                            <div className="sc-pillar-top">
                              <span className="sc-pillar-letter">{key}</span>
                              <div className="sc-pillar-names">
                                <strong>{pillar.pillar_name}</strong>
                                <span className="sc-pillar-weight">Weight: {pillar.weight} pts</span>
                              </div>
                              <span className="sc-pillar-score">{pillar.score} / {pillar.weight}</span>
                            </div>
                            <div className="sc-pillar-verdict">{pillar.verdict}</div>
                            <div className="sc-pillar-details">
                              {Object.entries(pillar.details || {}).map(([dKey, dVal]) => (
                                <div key={dKey} className="sc-pdetail-row">
                                  <span>{dKey.replace(/_/g, ' ')}:</span>
                                  <strong>{dVal}</strong>
                                </div>
                              ))}
                            </div>
                          </div>
                        ))}
                      </div>

                      {/* Institutional Undercut & Rally (U&R) Shakeout Box */}
                      {activeStock.ur_info?.has_ur_setup && (
                        <div className="sc-ur-alert-box">
                          <div className="sc-ur-alert-header">
                            <Zap size={22} color="#fbbf24" />
                            <div>
                              <h4>⚡ Institutional Undercut & Rally (U&R) Shakeout Active!</h4>
                              <p>
                                Prior support low (${activeStock.ur_info.prior_low || activeStock.ur_info.ur_prior_low || activeStock.ur_info.shakeout_low}) was undercut by {activeStock.ur_info.undercut_pct ?? ((( (activeStock.ur_info.ur_prior_low || 1) - (activeStock.ur_info.ur_shakeout_low || 1) ) / (activeStock.ur_info.ur_prior_low || 1) * 100).toFixed(1))}% down to ${activeStock.ur_info.shakeout_low || activeStock.ur_info.ur_shakeout_low} and swiftly reclaimed. High R/R early entry pivot inside the base before the main breakout ceiling!
                              </p>
                            </div>
                          </div>
                          <div className="sc-ur-details-grid">
                            <div className="sc-ur-detail">
                              <span>Early U&R Pivot:</span>
                              <strong style={{ color: '#10b981' }}>${activeStock.ur_info.undercut_pivot || activeStock.ur_info.ur_pivot_price}</strong>
                            </div>
                            <div className="sc-ur-detail">
                              <span>Shakeout Low Floor:</span>
                              <strong style={{ color: '#ef4444' }}>${activeStock.ur_info.shakeout_low || activeStock.ur_info.ur_shakeout_low || activeStock.ur_info.ur_stop_price}</strong>
                            </div>
                            <div className="sc-ur-detail">
                              <span>Headstart to Ceiling:</span>
                              <strong style={{ color: '#38bdf8' }}>+{activeStock.ur_info.gain_to_base_high || 0}%</strong>
                            </div>
                            <div className="sc-ur-detail">
                              <span>Action Directive:</span>
                              <strong>{activeStock.ur_info.action_note || activeStock.ur_info.ur_description || `Enter near $${activeStock.ur_info.ur_pivot_price} | Hard Stop @ $${activeStock.ur_info.ur_shakeout_low}`}</strong>
                            </div>
                          </div>
                        </div>
                      )}

                      {/* Interactive O'Neil 3-Tier Order Ticket Card */}
                      <div className="sc-execution-card">
                        <div className="sc-exec-header">
                          <Target size={24} color="#10b981" />
                          <div style={{ flex: 1 }}>
                            <h4>William O'Neil 3-Tier Scale-In Execution Ticket</h4>
                            <p>Disciplined rules: 50% initial pivot breakout, 30% on +2% follow-through confirmation, 20% on first 10w MA test.</p>
                          </div>
                          <button 
                            className="sc-copy-ticket-btn"
                            onClick={handleCopyOrderTicket}
                          >
                            <Copy size={14} />
                            {copiedTicket ? 'Copied to Clipboard!' : 'Copy Order Ticket'}
                          </button>
                        </div>

                        {/* 3-Tier Scale-In Cards */}
                        <div className="sc-tiers-grid">
                          <div className="sc-tier-card">
                            <div className="sc-tier-badge">Tier 1: Pivot Breakout (50%)</div>
                            <div className="sc-tier-price">${activeStock.playbook?.scale_in_ticket?.tier_1?.trigger_price}</div>
                            <div className="sc-tier-action">{activeStock.playbook?.scale_in_ticket?.tier_1?.action}</div>
                          </div>

                          <div className="sc-tier-card">
                            <div className="sc-tier-badge">Tier 2: +2% Confirmation (30%)</div>
                            <div className="sc-tier-price" style={{ color: '#38bdf8' }}>${activeStock.playbook?.scale_in_ticket?.tier_2?.trigger_price}</div>
                            <div className="sc-tier-action">{activeStock.playbook?.scale_in_ticket?.tier_2?.action}</div>
                          </div>

                          <div className="sc-tier-card">
                            <div className="sc-tier-badge">Tier 3: 10w MA Reload (20%)</div>
                            <div className="sc-tier-price" style={{ color: '#a855f7' }}>${activeStock.playbook?.scale_in_ticket?.tier_3?.trigger_price}</div>
                            <div className="sc-tier-action">{activeStock.playbook?.scale_in_ticket?.tier_3?.action}</div>
                          </div>
                        </div>

                        {/* Key Metrics Grid */}
                        <div className="sc-exec-metrics-grid">
                          <div className="sc-exec-metric">
                            <div className="sc-em-label">Pivot Buy Point</div>
                            <div className="sc-em-val">${activeStock.playbook?.pivot_buy_point}</div>
                            <div className="sc-em-sub">Base Breakout Ceiling</div>
                          </div>

                          <div className="sc-exec-metric">
                            <div className="sc-em-label">5% Buy Zone</div>
                            <div className="sc-em-val" style={{ color: '#10b981' }}>
                              ${activeStock.playbook?.buy_zone_min} - ${activeStock.playbook?.buy_zone_max}
                            </div>
                            <div className="sc-em-sub">Strict No-Chase Zone</div>
                          </div>

                          <div className="sc-exec-metric">
                            <div className="sc-em-label">Stop Loss ({activeStock.playbook?.stop_loss_pct})</div>
                            <div className="sc-em-val" style={{ color: '#ef4444' }}>
                              ${activeStock.playbook?.stop_loss_price}
                            </div>
                            <div className="sc-em-sub">Strict Capital Defense Cut</div>
                          </div>

                          <div className="sc-exec-metric">
                            <div className="sc-em-label">Profit Target 1 (+22%)</div>
                            <div className="sc-em-val" style={{ color: '#38bdf8' }}>
                              ${activeStock.playbook?.profit_target_1}
                            </div>
                            <div className="sc-em-sub">20-25% Standard Rule</div>
                          </div>

                          <div className="sc-exec-metric">
                            <div className="sc-em-label">Profit Target 2 (+35%)</div>
                            <div className="sc-em-val" style={{ color: '#a855f7' }}>
                              ${activeStock.playbook?.profit_target_2}
                            </div>
                            <div className="sc-em-sub">Climax / 8-Week Rule</div>
                          </div>

                          <div className="sc-exec-metric">
                            <div className="sc-em-label">Risk / Reward Ratio</div>
                            <div className="sc-em-val" style={{ color: '#10b981' }}>
                              {activeStock.playbook?.risk_reward_ratio}
                            </div>
                            <div className="sc-em-sub">Institutional Edge</div>
                          </div>
                        </div>

                        {/* Interactive Dynamic Position Sizing Simulator */}
                        <div className="sc-simulator-card">
                          <div className="sc-sim-header">
                            <div className="sc-sim-title-wrap">
                              <Percent size={20} color="#f59e0b" />
                              <div>
                                <h4>Dynamic Account Capital & Risk Position Simulator</h4>
                                <p>Adjust account equity and risk budget to simulate precise position sizing & scale-in orders.</p>
                              </div>
                            </div>

                            <div className="sc-sim-risk-pills">
                              <span className="sc-sim-pill-label">Risk Rule:</span>
                              {[0.5, 1.0, 2.0].map((r) => (
                                <button
                                  key={r}
                                  type="button"
                                  className={`sc-risk-pill ${simulatorRiskPct === r ? 'active' : ''}`}
                                  onClick={() => setSimulatorRiskPct(r)}
                                >
                                  {r}% Risk
                                </button>
                              ))}
                            </div>
                          </div>

                          <div className="sc-sim-controls">
                            <div className="sc-slider-wrap">
                              <div className="sc-slider-label-row">
                                <span>Account Portfolio Equity:</span>
                                <strong className="sc-sim-equity-val">${simulatorAccount.toLocaleString()}</strong>
                              </div>
                              <input 
                                type="range" 
                                min="10000" 
                                max="500000" 
                                step="5000"
                                value={simulatorAccount}
                                onChange={(e) => setSimulatorAccount(Number(e.target.value))}
                                className="sc-equity-slider"
                              />
                              <div className="sc-slider-presets">
                                {[25000, 50000, 100000, 250000, 500000].map((amt) => (
                                  <button 
                                    key={amt} 
                                    type="button" 
                                    onClick={() => setSimulatorAccount(amt)} 
                                    className={`sc-preset-btn ${simulatorAccount === amt ? 'active' : ''}`}
                                  >
                                    ${amt >= 1000 ? `${amt / 1000}k` : amt}
                                  </button>
                                ))}
                              </div>
                            </div>
                          </div>

                          {/* Live Computed Sizing Output */}
                          {(() => {
                            const pivot = activeStock.playbook?.pivot_buy_point || activeStock.current_price || 100;
                            const stop = activeStock.playbook?.stop_loss_price || (pivot * 0.93);
                            const riskPerShare = Math.max(0.01, pivot - stop);
                            const totalMaxRiskDollars = simulatorAccount * (simulatorRiskPct / 100);
                            const simShares = Math.max(1, Math.floor(totalMaxRiskDollars / riskPerShare));
                            const totalSimCapital = simShares * pivot;
                            const pctOfAccount = Math.min(100, ((totalSimCapital / simulatorAccount) * 100)).toFixed(1);

                            const t1Shares = Math.round(simShares * 0.5);
                            const t2Shares = Math.round(simShares * 0.3);
                            const t3Shares = Math.max(0, simShares - t1Shares - t2Shares);

                            return (
                              <div className="sc-sim-results-grid">
                                <div className="sc-sim-res-box">
                                  <span className="sc-sim-res-lbl">Max Dollar Risk ({simulatorRiskPct}%)</span>
                                  <strong className="sc-sim-res-val" style={{ color: '#ef4444' }}>${Math.round(totalMaxRiskDollars).toLocaleString()}</strong>
                                  <span className="sc-sim-res-sub">Capital at risk if stop is triggered</span>
                                </div>

                                <div className="sc-sim-res-box">
                                  <span className="sc-sim-res-lbl">Total Position Size</span>
                                  <strong className="sc-sim-res-val" style={{ color: '#10b981' }}>{simShares.toLocaleString()} shares</strong>
                                  <span className="sc-sim-res-sub">Based on ${(riskPerShare).toFixed(2)}/sh stop distance</span>
                                </div>

                                <div className="sc-sim-res-box">
                                  <span className="sc-sim-res-lbl">Total Capital Allocated</span>
                                  <strong className="sc-sim-res-val" style={{ color: '#38bdf8' }}>${Math.round(totalSimCapital).toLocaleString()}</strong>
                                  <span className="sc-sim-res-sub">{pctOfAccount}% of total portfolio</span>
                                </div>

                                <div className="sc-sim-res-box">
                                  <span className="sc-sim-res-lbl">Scale-In Plan (Shares)</span>
                                  <strong className="sc-sim-res-val" style={{ color: '#c084fc', fontSize: '0.95rem' }}>
                                    T1: {t1Shares} • T2: {t2Shares} • T3: {t3Shares}
                                  </strong>
                                  <span className="sc-sim-res-sub">50% Breakout, 30% Confirm, 20% 10w MA</span>
                                </div>
                              </div>
                            );
                          })()}
                        </div>
                      </div>
                    </div>
                  )}
                </div>
              </>
            )}
          </div>
        </div>
      )}

      {/* Stan Weinstein Sector Stage 4-Quadrant Rotation Matrix Modal */}
      {showQuadrantModal && (
        <div className="sc-modal-overlay" onClick={() => setShowQuadrantModal(false)}>
          <div className="sc-quadrant-modal-content" onClick={(e) => e.stopPropagation()}>
            {/* Header */}
            <div className="sc-qmodal-header">
              <div className="sc-qmodal-title-area">
                <div className="sc-qmodal-title-icon">
                  <Compass size={24} />
                </div>
                <div>
                  <div style={{ display: 'flex', alignItems: 'center', gap: '0.65rem' }}>
                    {isDrilldownMode && (
                      <button
                        className="sc-qdrilldown-back-btn"
                        onClick={handleBackToMacro}
                        title="Back to All Sectors & Themes Overview"
                      >
                        <ArrowLeft size={15} />
                        <span>All Sectors</span>
                      </button>
                    )}
                    <h2>
                      {isDrilldownMode
                        ? `${drilldownEtf} Constituent Stocks 4-Quadrant Rotation Matrix 🧭`
                        : 'Stan Weinstein Sector Stage 4-Quadrant Rotation Matrix 🧭'}
                    </h2>
                  </div>
                  <p className="sc-qmodal-subtitle">
                    {isDrilldownMode
                      ? `Drilldown: ${drilldownData?.etf_name || `${drilldownEtf} Basket`} • ${activeQuadrantData?.sector_etfs?.length || 0} Pure-Play Constituent Stocks plotted relative to ${drilldownEtf} anchor`
                      : 'Tracking 36 US Sector & Thematic ETFs + Market Benchmarks • Dynamic Movement Arcs • Real-Time Stage Transition Radar'}
                  </p>
                </div>
              </div>

              <div className="sc-qmodal-header-actions">
                <button 
                  className="sc-refresh-btn" 
                  onClick={() => {
                    if (isDrilldownMode) {
                      loadEtfDrilldown(drilldownEtf, quadrantLookback, quadrantMode, true);
                    } else {
                      loadQuadrantData(quadrantLookback, quadrantMode, true);
                    }
                  }}
                  disabled={quadrantLoading || drilldownLoading}
                  style={{ padding: '0.45rem 0.9rem', fontSize: '0.8rem' }}
                >
                  <RefreshCw size={14} className={(quadrantLoading || drilldownLoading) ? 'sc-spin' : ''} />
                  {(quadrantLoading || drilldownLoading) ? 'Updating...' : 'Refresh Matrix'}
                </button>
                <button 
                  className="sc-qmodal-close-btn" 
                  onClick={() => setShowQuadrantModal(false)}
                >
                  <X size={20} />
                </button>
              </div>
            </div>

            {/* Modal Body */}
            <div className="sc-qmodal-body">
              {(quadrantLoading && !quadrantData) || (drilldownLoading && !drilldownData) ? (
                <div className="sc-modal-loading" style={{ minHeight: '420px' }}>
                  <Flame size={40} className="sc-flame-icon sc-spin" />
                  <p>
                    {isDrilldownMode
                      ? `Calculating 4-Quadrant Stage Arcs for ${drilldownEtf} Basket Holdings...`
                      : 'Calculating 4-Quadrant Stage Arcs for Sector ETFs...'}
                  </p>
                </div>
              ) : (quadrantError && !drilldownEtf) ? (
                <div className="sc-modal-error" style={{ minHeight: '420px' }}>
                  <AlertTriangle size={40} color="#ef4444" />
                  <h3>Error Loading Sector Stage Matrix</h3>
                  <p>{quadrantError}</p>
                  <button className="sc-btn-primary" onClick={() => loadQuadrantData(quadrantLookback, quadrantMode, true)}>
                    Retry
                  </button>
                </div>
              ) : (drilldownError && isDrilldownMode) ? (
                <div className="sc-modal-error" style={{ minHeight: '420px' }}>
                  <AlertTriangle size={40} color="#ef4444" />
                  <h3>Error Loading {drilldownEtf} Basket Constituents</h3>
                  <p>{drilldownError}</p>
                  <div style={{ display: 'flex', gap: '0.75rem', marginTop: '1rem' }}>
                    <button className="sc-btn-primary" onClick={() => loadEtfDrilldown(drilldownEtf, quadrantLookback, quadrantMode, true)}>
                      Retry
                    </button>
                    <button className="sc-btn-secondary" onClick={handleBackToMacro}>
                      Back to All Sectors
                    </button>
                  </div>
                </div>
              ) : (
                <>
                  {/* ETF Drilldown Top Banner & Quick Basket Switcher */}
                  {isDrilldownMode && (
                    <div className="sc-qdrilldown-banner">
                      <div className="sc-qdrilldown-left">
                        <span className="sc-qdrilldown-badge">ETF BASKET DRILLDOWN</span>
                        <span className="sc-qdrilldown-ticker">{drilldownEtf}</span>
                        <span className="sc-qdrilldown-name">
                          {drilldownData?.etf_name || `${drilldownEtf} Basket`}
                        </span>
                        <span className="sc-qdrilldown-count">
                          {activeQuadrantData?.sector_etfs?.length || 0} Pure-Play Stocks
                        </span>
                      </div>

                      <div className="sc-qdrilldown-chips-wrap">
                        <span className="sc-qdrilldown-chips-label">Quick Switch:</span>
                        <div className="sc-qdrilldown-chips">
                          {POPULAR_DRILLDOWN_ETFS.map((sym) => (
                            <button
                              key={sym}
                              className={`sc-qdrilldown-chip ${drilldownEtf === sym ? 'active' : ''}`}
                              onClick={() => handleOpenDrilldown(sym)}
                            >
                              {sym}
                            </button>
                          ))}
                        </div>
                      </div>
                    </div>
                  )}

                  {/* Controls Bar: Lookback + Coordinates + Category/Stage Filters */}
                  <div className="sc-qmodal-controls-bar">
                    <div className="sc-qcontrols-left">
                      <span className="sc-qctrl-label">Lookback Trail:</span>
                      <div className="sc-qbtn-group">
                        {[
                          { val: 5, label: '5 Weeks' },
                          { val: 10, label: '10 Weeks' },
                          { val: 15, label: '15 Weeks' }
                        ].map(lb => (
                          <button
                            key={lb.val}
                            className={`sc-qbtn ${quadrantLookback === lb.val ? 'active' : ''}`}
                            onClick={() => {
                              setQuadrantLookback(lb.val);
                              if (isDrilldownMode) {
                                loadEtfDrilldown(drilldownEtf, lb.val, quadrantMode, false);
                              } else {
                                loadQuadrantData(lb.val, quadrantMode, false);
                              }
                            }}
                          >
                            {lb.label}
                          </button>
                        ))}
                      </div>

                      <span className="sc-qctrl-label" style={{ marginLeft: '0.5rem' }}>Coordinates:</span>
                      <div className="sc-qbtn-group">
                        <button
                          className={`sc-qbtn ${quadrantMode === 'stage' ? 'active' : ''}`}
                          onClick={() => {
                            setQuadrantMode('stage');
                            if (isDrilldownMode) {
                              loadEtfDrilldown(drilldownEtf, quadrantLookback, 'stage', false);
                            } else {
                              loadQuadrantData(quadrantLookback, 'stage', false);
                            }
                          }}
                        >
                          Weinstein Stage Model
                        </button>
                        <button
                          className={`sc-qbtn ${quadrantMode === 'rrg' ? 'active' : ''}`}
                          onClick={() => {
                            setQuadrantMode('rrg');
                            if (isDrilldownMode) {
                              loadEtfDrilldown(drilldownEtf, quadrantLookback, 'rrg', false);
                            } else {
                              loadQuadrantData(quadrantLookback, 'rrg', false);
                            }
                          }}
                        >
                          Mansfield RS Ratio / ROC
                        </button>
                      </div>
                    </div>

                    <div className="sc-qcontrols-right">
                      <span className="sc-qctrl-label">
                        {isDrilldownMode ? 'Holdings Stage Filter:' : 'Theme & Sector Filter:'}
                      </span>
                      <div className="sc-qcategory-strip-wrap">
                        <div className="sc-qcategory-strip" ref={categoryStripScrollRef}>
                          <div className="sc-qcategory-strip-inner">
                            {(activeQuadrantData?.available_themes || [
                              { id: 'ALL', label: 'All ETFs' }
                            ]).map(cat => (
                              <button
                                key={cat.id}
                                className={`sc-qcat-pill ${activeSectorFilter === cat.id ? 'active' : ''}`}
                                onClick={() => setActiveSectorFilter(cat.id)}
                                title={cat.label}
                              >
                                <span>{cat.label}</span>
                                {cat.count !== undefined && (
                                  <span className="sc-qcat-count">{cat.count}</span>
                                )}
                              </button>
                            ))}
                          </div>
                        </div>
                        <SectionHorizontalSlider targetRef={categoryStripScrollRef} label="Theme & Sector Filters" compact={true} step={140} />
                      </div>
                    </div>
                  </div>

                  {/* Section 1: Main Grid: Chart & Slider on Left, HUD on Right with Horizontal Slider */}
                  <div className="sc-qsection-block">
                    <div className="sc-qscroll-container" ref={mainGridScrollRef}>
                      <div className="sc-qmain-grid">
                        {/* 4-Quadrant Chart Container */}
                        <div className="sc-qchart-card">
                          <SectorStageQuadrantChart
                            data={activeQuadrantData}
                            activeFilter={activeSectorFilter}
                            hoveredTicker={hoveredQuadrantEtf}
                            setHoveredTicker={setHoveredQuadrantEtf}
                            selectedTicker={selectedQuadrantEtf}
                            setSelectedTicker={setSelectedQuadrantEtf}
                            animationStep={animationStep}
                            mode={quadrantMode}
                            isDrilldown={isDrilldownMode}
                            onDrilldown={handleOpenDrilldown}
                          />

                          {/* Real-Time Stage Transition Radar & Quadrant Chart Horizontal Timeline Slider - Placed directly UNDER Quadrant Graph */}
                          <SectorStageTimelineSlider
                            animationStep={animationStep}
                            setAnimationStep={setAnimationStep}
                            maxSteps={quadrantLookback}
                            isPlaying={isPlayingAnimation}
                            setIsPlaying={setIsPlayingAnimation}
                            activeData={activeQuadrantData}
                          />
                        </div>

                        {/* HUD Inspector Card */}
                        <SectorStageHudCard
                          etf={
                            (activeQuadrantData?.sector_etfs || []).find(e => e.ticker === (hoveredQuadrantEtf || selectedQuadrantEtf)) ||
                            activeQuadrantData?.sector_etfs?.[0]
                          }
                          onOpenAnalysis={openStockModal}
                          isDrilldown={isDrilldownMode}
                          onDrilldown={handleOpenDrilldown}
                          onBackToMacro={handleBackToMacro}
                          animationStep={animationStep}
                          quadrantLookback={quadrantLookback}
                        />
                      </div>
                    </div>
                    {/* Horizontal Slider directly under Main 4-Quadrant Graph & ETF HUD Card Section */}
                    <SectionHorizontalSlider targetRef={mainGridScrollRef} label="Quadrant Graph & ETF HUD Card" step={200} />
                  </div>

                  {/* Stage Transition Radar Grid (Dynamically scrubbed by Horizontal Slider!) */}
                  <SectorStageTransitionRadar
                    transitions={dynamicTransitions}
                    sectorEtfs={activeQuadrantData?.sector_etfs || []}
                    selectedTicker={selectedQuadrantEtf}
                    onSelectEtf={(ticker) => {
                      setSelectedQuadrantEtf(ticker);
                      setHoveredQuadrantEtf(ticker);
                    }}
                    isDrilldown={isDrilldownMode}
                    onDrilldown={handleOpenDrilldown}
                  />

                  {/* Sector Rotation Leaderboard Table */}
                  <SectorStageLeaderboardTable
                    sectorEtfs={activeQuadrantData?.sector_etfs || []}
                    activeFilter={activeSectorFilter}
                    selectedTicker={selectedQuadrantEtf}
                    onSelectEtf={(ticker) => {
                      setSelectedQuadrantEtf(ticker);
                      setHoveredQuadrantEtf(ticker);
                    }}
                    onOpenAnalysis={openStockModal}
                    isDrilldown={isDrilldownMode}
                    drilldownEtf={drilldownEtf}
                    onDrilldown={handleOpenDrilldown}
                    onBackToMacro={handleBackToMacro}
                  />
                </>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

function intVal(num) {
  return Math.round(num || 0);
}

// Dual-Pane SVG Chart (Price Candlesticks + 10w/30w MAs + Pocket Pivots + Mansfield RS + VCP Waves)
function StageChartCanvas({ chartData, playbook, vcp_info, showVcpWaves = true, hoveredWaveIdx, setHoveredWaveIdx, onHover }) {
  const containerRef = useRef(null);
  const [width, setWidth] = useState(900);

  useEffect(() => {
    const handleResize = () => {
      if (containerRef.current) {
        setWidth(containerRef.current.clientWidth);
      }
    };
    handleResize();
    window.addEventListener('resize', handleResize);
    return () => window.removeEventListener('resize', handleResize);
  }, []);

  if (!chartData || chartData.length === 0) {
    return <div className="sc-no-chart">No chart history available.</div>;
  }

  // Dimensions
  const height = 440;
  const padding = { top: 32, right: 65, bottom: 20, left: 20 };
  const upperHeight = 280;
  const gap = 20;
  const lowerHeight = height - upperHeight - gap - padding.top - padding.bottom;

  // Zoom & Pan Interactive State
  const [zoomLevel, setZoomLevel] = useState(1.0);
  const [sliderPos, setSliderPos] = useState(100);
  const isDraggingRef = useRef(false);
  const dragStartXRef = useRef(0);
  const dragStartSliderPosRef = useRef(100);
  const [isDragging, setIsDragging] = useState(false);

  useEffect(() => {
    setZoomLevel(1.0);
    setSliderPos(100);
  }, [chartData?.length]);

  // Compute sliced visible bars based on zoomLevel and sliderPos
  const allBars = chartData || [];
  const baseWindowSize = allBars.length;
  const windowSize = Math.max(12, Math.min(allBars.length, Math.round(baseWindowSize / zoomLevel)));
  const maxOffset = Math.max(0, allBars.length - windowSize);
  const offset = Math.round((sliderPos / 100) * maxOffset);

  const visibleBars = useMemo(() => {
    return allBars.slice(offset, offset + windowSize);
  }, [allBars, offset, windowSize]);

  // Usable canvas dimensions
  const usableWidth = width - padding.left - padding.right;

  // Mouse wheel zoom listener
  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;
    const handleWheelZoom = (e) => {
      e.preventDefault();
      if (e.deltaY < 0) {
        setZoomLevel(prev => Math.min(4.0, Number((prev * 1.15).toFixed(2))));
      } else {
        setZoomLevel(prev => Math.max(0.6, Number((prev * 0.85).toFixed(2))));
      }
    };
    el.addEventListener('wheel', handleWheelZoom, { passive: false });
    return () => el.removeEventListener('wheel', handleWheelZoom);
  }, []);

  // Mouse drag panning handlers
  const handleMouseDown = (e) => {
    if (e.button !== 0) return;
    if (e.target.closest('button') || e.target.closest('input')) return;
    isDraggingRef.current = true;
    dragStartXRef.current = e.clientX;
    dragStartSliderPosRef.current = sliderPos;
    setIsDragging(true);
  };

  const handleMouseMove = (e) => {
    if (isDraggingRef.current && maxOffset > 0) {
      const dx = e.clientX - dragStartXRef.current;
      const pctDelta = (dx / (usableWidth || 800)) * 100 * 0.85;
      const newPos = Math.max(0, Math.min(100, dragStartSliderPosRef.current - pctDelta));
      setSliderPos(Number(newPos.toFixed(1)));
    }
  };

  const handleMouseUp = () => {
    if (isDraggingRef.current) {
      isDraggingRef.current = false;
      setIsDragging(false);
    }
  };

  // Price Scale computed on visible bars
  const prices = visibleBars.flatMap(b => [b.high, b.low, b.ma10, b.ma30, b.pivot_line].filter(p => p !== null && !isNaN(p)));
  const minPrice = prices.length > 0 ? Math.min(...prices) * 0.96 : 10;
  const maxPrice = prices.length > 0 ? Math.max(...prices) * 1.04 : 100;
  const priceRange = maxPrice - minPrice || 1;

  const getY = (val) => {
    if (val === null || val === undefined || isNaN(val) || !isFinite(val)) return padding.top + upperHeight;
    const res = padding.top + upperHeight - ((val - minPrice) / priceRange) * upperHeight;
    return (isNaN(res) || !isFinite(res)) ? padding.top + upperHeight : Number(res.toFixed(2));
  };

  // Mansfield RS Scale computed on visible bars
  const rsVals = visibleBars.map(b => (b.mansfield_rs && !isNaN(b.mansfield_rs) && isFinite(b.mansfield_rs)) ? b.mansfield_rs : 0);
  const maxRsAbs = Math.max(10, Math.max(...rsVals.map(v => Math.abs(v) || 0))) * 1.15;
  const lowerTop = padding.top + upperHeight + gap;

  const getRsY = (val) => {
    if (val === null || val === undefined || isNaN(val) || !isFinite(val)) return lowerTop + lowerHeight / 2;
    const normalized = (val - (-maxRsAbs)) / (2 * maxRsAbs || 1);
    const res = lowerTop + lowerHeight - normalized * lowerHeight;
    return (isNaN(res) || !isFinite(res)) ? lowerTop + lowerHeight / 2 : Number(res.toFixed(2));
  };

  const zeroRsY = getRsY(0);

  // X coordinate
  const barWidth = Math.max(2, Math.min(22, (usableWidth / Math.max(1, visibleBars.length)) * 0.75));
  const getX = (index) => {
    if (index === null || index === undefined || isNaN(index) || !isFinite(index)) return padding.left;
    const denominator = Math.max(1, visibleBars.length - 1);
    const res = padding.left + (index / denominator) * usableWidth;
    return (isNaN(res) || !isFinite(res)) ? padding.left : Number(res.toFixed(2));
  };

  // Helper to map daily date string to containing weekly bar (or nearest bar) in visibleBars
  const findNearestBarIndex = (dateStr) => {
    if (!dateStr || !visibleBars || visibleBars.length === 0) return -1;
    const targetTime = new Date(dateStr).getTime();
    if (isNaN(targetTime) || !isFinite(targetTime)) return -1;

    // Detect weekly cadence (>= 4.5 days median step between adjacent bars)
    let isWeeklyCadence = false;
    if (visibleBars.length >= 3) {
      const t0 = new Date(visibleBars[0]?.date).getTime();
      const t1 = new Date(visibleBars[1]?.date).getTime();
      if (isFinite(t0) && isFinite(t1) && (t1 - t0) >= 4.5 * 86400000) {
        isWeeklyCadence = true;
      }
    }

    if (isWeeklyCadence) {
      for (let i = 0; i < visibleBars.length; i++) {
        const bDate = visibleBars[i]?.date;
        if (!bDate) continue;
        const barTime = new Date(bDate).getTime();
        if (!isFinite(barTime)) continue;
        const forwardDiff = barTime - targetTime;
        if (forwardDiff >= 0 && forwardDiff <= 6 * 86400000) {
          return i;
        }
      }
    }

    let closestIdx = -1;
    let minDiff = Infinity;
    for (let i = 0; i < visibleBars.length; i++) {
      const bDate = visibleBars[i]?.date;
      if (!bDate) continue;
      const barTime = new Date(bDate).getTime();
      if (isNaN(barTime) || !isFinite(barTime)) continue;
      const diff = Math.abs(barTime - targetTime);
      if (diff < minDiff) {
        minDiff = diff;
        closestIdx = i;
      }
    }
    if (minDiff > 14 * 86400000) return -1;
    return closestIdx;
  };

  // Calculate VCP Waves coordinates on visibleBars
  const vcpWaves = useMemo(() => {
    if (!vcp_info || !vcp_info.waves_detail || vcp_info.waves_detail.length === 0) return [];
    return vcp_info.waves_detail.map((w, idx) => {
      const pIdx = findNearestBarIndex(w.peak_date);
      const tIdx = findNearestBarIndex(w.trough_date);
      if (pIdx === -1 || tIdx === -1) return null;
      const xP = getX(pIdx);
      const yP = getY(w.peak_price);
      const xT = getX(tIdx);
      const yT = getY(w.trough_price);
      if ([xP, yP, xT, yT].some(v => v === undefined || v === null || isNaN(v) || !isFinite(v))) return null;
      return {
        ...w,
        idx,
        pIdx,
        tIdx,
        xPeak: xP,
        yPeak: yP,
        xTrough: xT,
        yTrough: yT
      };
    }).filter(Boolean);
  }, [vcp_info, visibleBars, width]);

  // Build MA lines paths on visibleBars
  let ma10Path = '';
  let ma30Path = '';
  let rsPath = '';

  visibleBars.forEach((b, i) => {
    const x = getX(i);
    if (!isFinite(x)) return;
    if (b.ma10 !== undefined && b.ma10 !== null && !isNaN(b.ma10) && isFinite(b.ma10)) {
      const y10 = getY(b.ma10);
      if (isFinite(y10)) {
        ma10Path += ma10Path === '' ? `M ${x} ${y10}` : ` L ${x} ${y10}`;
      }
    }
    if (b.ma30 !== undefined && b.ma30 !== null && !isNaN(b.ma30) && isFinite(b.ma30)) {
      const y30 = getY(b.ma30);
      if (isFinite(y30)) {
        ma30Path += ma30Path === '' ? `M ${x} ${y30}` : ` L ${x} ${y30}`;
      }
    }
    if (b.mansfield_rs !== undefined && b.mansfield_rs !== null && !isNaN(b.mansfield_rs) && isFinite(b.mansfield_rs)) {
      const yRs = getRsY(b.mansfield_rs);
      if (isFinite(yRs)) {
        rsPath += rsPath === '' ? `M ${x} ${yRs}` : ` L ${x} ${yRs}`;
      }
    }
  });

  const pivotY = getY(playbook?.pivot_buy_point);
  const buyMaxY = getY(playbook?.buy_zone_max);
  const buyZoneHeight = Math.max(0, pivotY - buyMaxY);

  return (
    <div 
      className={`sc-canvas-container ${isDragging ? 'is-dragging' : ''}`} 
      ref={containerRef}
      onMouseDown={handleMouseDown}
      onMouseMove={handleMouseMove}
      onMouseUp={handleMouseUp}
      onMouseLeave={handleMouseUp}
    >
      {/* Floating Interactive Zoom & Pan Controls */}
      <div className="sc-chart-zoom-toolbar">
        <button 
          className="sc-zoom-btn" 
          onClick={() => setZoomLevel(prev => Math.min(4.0, Number((prev * 1.25).toFixed(2))))} 
          title="Zoom In (or Mouse Wheel Up)"
        >
          <ZoomIn size={13} />
        </button>
        <button 
          className="sc-zoom-btn" 
          onClick={() => setZoomLevel(prev => Math.max(0.6, Number((prev * 0.8).toFixed(2))))} 
          title="Zoom Out (or Mouse Wheel Down)"
        >
          <ZoomOut size={13} />
        </button>
        <button 
          className="sc-zoom-btn fit-btn" 
          onClick={() => { setZoomLevel(1.0); setSliderPos(100); }} 
          title="Reset Zoom / Fit View"
        >
          <RotateCcw size={12} />
          <span>{Math.round(zoomLevel * 100)}%</span>
        </button>
        <div className="sc-zoom-badge">
          {visibleBars.length} / {allBars.length} bars
        </div>
      </div>
      <svg width={width} height={height} className="sc-svg-canvas">
        {/* Background grids */}
        <line x1={padding.left} y1={padding.top} x2={width - padding.right} y2={padding.top} stroke="#334155" strokeDasharray="3 3" opacity="0.4" />
        <line x1={padding.left} y1={padding.top + upperHeight * 0.5} x2={width - padding.right} y2={padding.top + upperHeight * 0.5} stroke="#334155" strokeDasharray="3 3" opacity="0.4" />
        <line x1={padding.left} y1={padding.top + upperHeight} x2={width - padding.right} y2={padding.top + upperHeight} stroke="#334155" opacity="0.8" />

        {/* Shaded 5% Buy Zone */}
        {playbook?.pivot_buy_point && (
          <g>
            <rect 
              x={padding.left} 
              y={buyMaxY} 
              width={usableWidth} 
              height={buyZoneHeight} 
              fill="#10b981" 
              fillOpacity="0.12" 
            />
            <line 
              x1={padding.left} 
              y1={pivotY} 
              x2={width - padding.right} 
              y2={pivotY} 
              stroke="#10b981" 
              strokeDasharray="4 4" 
              strokeWidth="1.5" 
            />
            <text x={width - padding.right + 5} y={pivotY + 4} fill="#10b981" fontSize="10" fontWeight="bold">
              PIVOT ${playbook.pivot_buy_point}
            </text>
          </g>
        )}

        {/* Candlesticks & Pocket Pivot Markers */}
        {visibleBars.map((bar, i) => {
          const x = getX(i);
          const isUp = bar.close >= bar.open;
          const candleColor = isUp ? '#10b981' : '#ef4444';
          const highY = getY(bar.high);
          const lowY = getY(bar.low);
          const openY = getY(bar.open);
          const closeY = getY(bar.close);
          const bodyY = Math.min(openY, closeY);
          const bodyHeight = Math.max(2, Math.abs(closeY - openY));

          return (
            <g 
              key={i} 
              className="sc-candle-group"
              onMouseEnter={() => onHover && onHover(bar)}
              onMouseLeave={() => onHover && onHover(null)}
            >
              {/* Pocket Pivot Purple Diamond Marker */}
              {bar.is_pocket_pivot && (
                <polygon 
                  points={`${x},${highY - 14} ${x + 5},${highY - 8} ${x},${highY - 2} ${x - 5},${highY - 8}`} 
                  fill="#c084fc" 
                  stroke="#7e22ce"
                  strokeWidth="1"
                />
              )}

              {/* Wick */}
              <line x1={x} y1={highY} x2={x} y2={lowY} stroke={candleColor} strokeWidth="1.2" />
              {/* Body */}
              <rect 
                x={x - barWidth / 2} 
                y={bodyY} 
                width={barWidth} 
                height={bodyHeight} 
                fill={candleColor} 
                rx="1"
              />
            </g>
          );
        })}

        {/* Moving Averages */}
        {ma30Path && (
          <path d={ma30Path} fill="none" stroke="#f59e0b" strokeWidth="2.5" />
        )}
        {ma10Path && (
          <path d={ma10Path} fill="none" stroke="#00f2fe" strokeWidth="2" />
        )}

        {/* VCP Contraction Waves, Floor/Ceiling Envelopes & Staggered Badges */}
        {showVcpWaves && vcpWaves.length > 0 && (
          <g className="sc-vcp-svg-layer">
            {/* Mark Minervini T1 Master Volatility Envelope Corridor */}
            {vcp_info?.t1_envelope && (() => {
              const t1CeilY = getY(vcp_info.t1_envelope.ceiling);
              const t1FloorY = getY(vcp_info.t1_envelope.floor);
              const xStart = vcpWaves[0]?.xPeak || padding.left;
              const xEnd = width - padding.right;
              const envHeight = Math.max(0, t1FloorY - t1CeilY);
              return (
                <g className="sc-vcp-envelope-layer">
                  <rect
                    x={xStart}
                    y={t1CeilY}
                    width={xEnd - xStart}
                    height={envHeight}
                    fill="rgba(168, 85, 247, 0.05)"
                    stroke="none"
                  />
                  <line
                    x1={xStart}
                    y1={t1CeilY}
                    x2={xEnd}
                    y2={t1CeilY}
                    stroke="#c084fc"
                    strokeWidth="1.5"
                    strokeDasharray="6 4"
                    opacity="0.85"
                  />
                  <text
                    x={Math.max(xStart + 70, xEnd - 8)}
                    y={t1CeilY - 4}
                    fill="#c084fc"
                    fontSize="9.5"
                    fontWeight="bold"
                    textAnchor="end"
                  >
                    P1 Base Ceiling: ${vcp_info.t1_envelope.ceiling} ({vcp_info.t1_envelope.depth_pct}% Master Depth)
                  </text>
                  <line
                    x1={xStart}
                    y1={t1FloorY}
                    x2={xEnd}
                    y2={t1FloorY}
                    stroke={vcp_info.has_ascending_floor ? "#f59e0b" : "#ef4444"}
                    strokeWidth="1.5"
                    strokeDasharray="6 4"
                    opacity="0.85"
                  />
                  <text
                    x={xStart + 8}
                    y={t1FloorY + 12}
                    fill={vcp_info.has_ascending_floor ? "#f59e0b" : "#ef4444"}
                    fontSize="9.5"
                    fontWeight="bold"
                  >
                    T1 Base Floor: ${vcp_info.t1_envelope.floor} {vcp_info.has_ascending_floor ? '(Nested Support)' : '(⚠️ Floor Breached)'}
                  </text>
                </g>
              );
            })()}

            {/* Shaded corridor between peak envelope and trough floor */}
            {vcpWaves.length >= 2 && (
              <polygon
                points={`
                  ${vcpWaves.map(w => `${w.xPeak},${w.yPeak}`).join(' ')} 
                  ${[...vcpWaves].reverse().map(w => `${w.xTrough},${w.yTrough}`).join(' ')}
                `}
                fill={vcp_info?.has_ascending_floor ? "rgba(168, 85, 247, 0.07)" : "rgba(239, 68, 68, 0.05)"}
                stroke="none"
              />
            )}

            {/* Ascending / Descending Floor Trendline connecting troughs */}
            {vcpWaves.length >= 2 && (
              <polyline
                points={vcpWaves.map(w => `${w.xTrough},${w.yTrough}`).join(' ')}
                fill="none"
                stroke={vcp_info?.has_ascending_floor ? "#10b981" : "#ef4444"}
                strokeWidth="2"
                strokeDasharray="4 3"
              />
            )}

            {/* Resistance Ceiling line connecting peaks */}
            {vcpWaves.length >= 2 && (
              <polyline
                points={vcpWaves.map(w => `${w.xPeak},${w.yPeak}`).join(' ')}
                fill="none"
                stroke="#a855f7"
                strokeWidth="1.8"
                strokeDasharray="4 3"
                opacity="0.8"
              />
            )}

            {/* Rebound lines between Trough[i] and Peak[i+1] */}
            {vcpWaves.map((w, i) => {
              if (i >= vcpWaves.length - 1) return null;
              const nextWave = vcpWaves[i + 1];
              return (
                <line
                  key={`vcp-rebound-${i}`}
                  x1={w.xTrough}
                  y1={w.yTrough}
                  x2={nextWave.xPeak}
                  y2={nextWave.yPeak}
                  stroke="#38bdf8"
                  strokeWidth="1.2"
                  strokeDasharray="3 3"
                  opacity="0.45"
                />
              );
            })}

            {/* Individual Contraction Waves (Peak -> Trough) with Envelope-Contained Non-Overlapping Badges */}
            {vcpWaves.map((w, i) => {
              const isFloorValid = vcp_info?.has_ascending_floor;
              const isHovered = hoveredWaveIdx === i;
              const isHighBreach = w.is_inside_prev_high === false;
              const isLowBreach = w.is_inside_prev_low === false || w.is_lower_low;
              const isBreach = !w.is_nested || isHighBreach || isLowBreach;
              const t1CeilY = vcp_info?.t1_envelope ? getY(vcp_info.t1_envelope.ceiling) : padding.top;
              // Keep T1 above P1 peak and nested T2+ strictly inside the envelope corridor below P1 Ceiling
              let badgeX = w.xPeak;
              let badgeY = Math.max(padding.top + 10, w.yPeak - 14);
              if (i > 0) {
                if (isHighBreach) {
                  badgeX = w.xPeak;
                  badgeY = Math.max(padding.top + 10, w.yPeak - 14);
                } else {
                  badgeX = (w.xPeak + w.xTrough) / 2;
                  const midY = (w.yPeak + w.yTrough) / 2;
                  badgeY = Math.max(t1CeilY + 12, Math.min(w.yTrough - 10, midY));
                }
              }

              return (
                <g 
                  key={`vcp-wave-${i}`} 
                  className="sc-vcp-wave-node"
                  style={{ cursor: 'pointer' }}
                  onMouseEnter={() => setHoveredWaveIdx && setHoveredWaveIdx(i)}
                  onMouseLeave={() => setHoveredWaveIdx && setHoveredWaveIdx(null)}
                >
                  {/* Wave Contraction Line */}
                  <line
                    x1={w.xPeak}
                    y1={w.yPeak}
                    x2={w.xTrough}
                    y2={w.yTrough}
                    stroke={isHovered ? "#38bdf8" : (isBreach ? "#ef4444" : "#c084fc")}
                    strokeWidth={isHovered ? "3" : "2"}
                    strokeDasharray={isHovered ? "none" : "4 2"}
                    opacity={hoveredWaveIdx !== null ? (isHovered ? 1.0 : 0.4) : 0.85}
                  />

                  {/* Peak Marker Dot */}
                  <circle 
                    cx={w.xPeak} 
                    cy={w.yPeak} 
                    r={isHovered ? "5.5" : "3.5"} 
                    fill="#a855f7" 
                    stroke="#ffffff" 
                    strokeWidth="1.2" 
                  />

                  {/* Trough Marker Dot */}
                  <circle
                    cx={w.xTrough}
                    cy={w.yTrough}
                    r={isHovered ? "6.0" : (isBreach ? "4.5" : "3.5")}
                    fill={isBreach ? "#ef4444" : (isFloorValid ? "#10b981" : "#f59e0b")}
                    stroke="#ffffff"
                    strokeWidth="1.2"
                  />

                  {/* Vertically Staggered Compact Badge */}
                  {!isNaN(badgeX) && !isNaN(badgeY) && (
                    <g transform={`translate(${badgeX}, ${badgeY})`}>
                      <rect
                        x="-25"
                        y="-8"
                        width="50"
                        height="16"
                        rx="4"
                        fill="#0f172a"
                        stroke={isBreach ? "#ef4444" : (isHovered ? "#38bdf8" : "#a855f7")}
                        strokeWidth={isHovered ? "1.8" : "1"}
                        opacity="0.95"
                      />
                      <text
                        x="0"
                        y="3.5"
                        fill={isBreach ? "#f87171" : (isHovered ? "#38bdf8" : "#e9d5ff")}
                        fontSize="8.5"
                        fontWeight="bold"
                        textAnchor="middle"
                      >
                        {w.wave}: -{w.depth_pct}%
                      </text>
                    </g>
                  )}

                  {/* Interactive Tooltip Card when Wave is Hovered */}
                  {isHovered && !isNaN(w.xPeak) && !isNaN(w.yPeak) && (
                    <g transform={`translate(${Math.min(width - padding.right - 200, Math.max(padding.left, (w.xPeak || 0) - 40))}, ${Math.max(padding.top, (w.yPeak || 0) - 65)})`}>
                      <rect
                        x="0"
                        y="0"
                        width="200"
                        height={isBreach ? 64 : 50}
                        rx="6"
                        fill="#0f172a"
                        stroke={isBreach ? "#ef4444" : "#38bdf8"}
                        strokeWidth="1.5"
                      />
                      <text x="8" y="16" fill={isBreach ? "#f87171" : "#38bdf8"} fontSize="10" fontWeight="bold">
                        ⚡ {w.wave} Contraction: -{w.depth_pct}%
                      </text>
                      <text x="8" y="30" fill="#e2e8f0" fontSize="9">
                        ${w.peak_price} ➔ ${w.trough_price} ({w.days || 7} days)
                      </text>
                      {w.dampening_ratio && w.wave !== 'T1' && (
                        <text x="8" y="44" fill="#38bdf8" fontSize="8.5">
                          Halving Ratio: {Math.round(w.dampening_ratio * 100)}% of prior wave
                        </text>
                      )}
                      {isHighBreach ? (
                        <text x="8" y="58" fill="#ef4444" fontSize="8.5" fontWeight="bold">
                          ⚠️ High Breach (${w.peak_price} exceeded prior wave)
                        </text>
                      ) : isLowBreach ? (
                        <text x="8" y="58" fill="#ef4444" fontSize="8.5" fontWeight="bold">
                          ⚠️ Floor / Lower-Low Breach (${w.trough_price} &lt; ${vcp_info?.t1_envelope?.floor})
                        </text>
                      ) : !w.is_nested ? (
                        <text x="8" y="58" fill="#ef4444" fontSize="8.5" fontWeight="bold">
                          ⚠️ Intra-Wave Envelope Breach
                        </text>
                      ) : null}
                    </g>
                  )}
                </g>
              );
            })}
          </g>
        )}

        {/* Price Labels on Right Axis */}
        <text x={width - padding.right + 5} y={getY(maxPrice) + 10} fill="#94a3b8" fontSize="10">${maxPrice.toFixed(0)}</text>
        <text x={width - padding.right + 5} y={getY(minPrice)} fill="#94a3b8" fontSize="10">${minPrice.toFixed(0)}</text>

        {/* LOWER PANE: MANSFIELD RELATIVE STRENGTH */}
        <g transform={`translate(0, 0)`}>
          <text x={padding.left} y={lowerTop - 6} fill="#94a3b8" fontSize="11" fontWeight="bold">
            STAN WEINSTEIN MANSFIELD RELATIVE STRENGTH (vs SPY)
          </text>

          {/* Zero baseline */}
          <line 
            x1={padding.left} 
            y1={zeroRsY} 
            x2={width - padding.right} 
            y2={zeroRsY} 
            stroke="#94a3b8" 
            strokeWidth="1.5" 
            strokeDasharray="2 2" 
          />
          <text x={width - padding.right + 5} y={zeroRsY + 4} fill="#94a3b8" fontSize="10">0.0 RS</text>

          {/* Mansfield RS Curve */}
          {rsPath && (
            <path d={rsPath} fill="none" stroke="#a855f7" strokeWidth="2.5" />
          )}

          {/* Mansfield RS Area fills */}
          {visibleBars.map((bar, i) => {
            const x = getX(i);
            const y = getRsY(bar.mansfield_rs);
            const isPos = bar.mansfield_rs >= 0;
            return (
              <line 
                key={`rs-bar-${i}`}
                x1={x} 
                y1={zeroRsY} 
                x2={x} 
                y2={y} 
                stroke={isPos ? '#10b981' : '#ef4444'} 
                strokeWidth={barWidth * 0.7}
                opacity="0.3"
              />
            );
          })}
        </g>
      </svg>

      {/* Timeline Viewport Scrubber Slider (shown when zoomed in) */}
      {maxOffset > 0 && (
        <div className="sc-pan-slider-bar">
          <span className="sc-pan-date">{visibleBars[0]?.date}</span>
          <input 
            type="range" 
            min="0" 
            max="100" 
            step="0.5"
            value={sliderPos} 
            onChange={(e) => setSliderPos(Number(e.target.value))}
            className="sc-pan-range-slider"
          />
          <span className="sc-pan-date">{visibleBars[visibleBars.length - 1]?.date}</span>
        </div>
      )}
    </div>
  );
}

// ==============================================================================
// UNIVERSAL SECTION HORIZONTAL SLIDER COMPONENT
// Dual-Mode Engine: Seamless Native Scrolling when content overflows (maxScroll > 2)
// + Dynamic Smooth Panning Transform when content fits (maxScroll <= 2).
// The slider is NEVER disabled, NEVER frozen, and ALWAYS responds instantaneously.
// ==============================================================================

function SectionHorizontalSlider({
  targetRef,
  label = "Section",
  step = 180,
  compact = false
}) {
  const [scrollProgress, setScrollProgress] = useState(0);
  const isDraggingRef = useRef(false);

  // Helper to read current target dimensions
  const getMetrics = useCallback(() => {
    if (!targetRef?.current) return { maxScroll: 0, scrollLeft: 0, clientWidth: 0, scrollWidth: 0 };
    const { scrollLeft, scrollWidth, clientWidth } = targetRef.current;
    const maxScroll = Math.max(0, scrollWidth - clientWidth);
    return { maxScroll, scrollLeft, clientWidth, scrollWidth };
  }, [targetRef]);

  // Apply horizontal position (percentage from 0 to 100)
  const applyPosition = useCallback((pct, dragging = false) => {
    const el = targetRef?.current;
    if (!el) return;
    const clampedPct = Math.min(100, Math.max(0, pct));
    const { maxScroll, clientWidth } = getMetrics();

    if (maxScroll > 2) {
      // Native scroll mode: content overflows
      if (el.firstElementChild) {
        el.firstElementChild.style.transform = '';
        el.firstElementChild.style.transition = '';
      }
      el.scrollLeft = (clampedPct / 100) * maxScroll;
    } else {
      // Pan mode: content fits in container, translate horizontally to shift right-side items into view
      const panDistance = Math.max(280, Math.min(600, Math.round(clientWidth * 0.3)));
      const shiftPx = (clampedPct / 100) * panDistance;
      if (el.firstElementChild) {
        el.firstElementChild.style.transform = `translateX(-${shiftPx}px)`;
        el.firstElementChild.style.transition = dragging ? 'none' : 'transform 0.25s ease-out';
      }
    }
  }, [targetRef, getMetrics]);

  // Sync scrollProgress when user scrolls natively via trackpad / mousewheel
  useEffect(() => {
    const el = targetRef?.current;
    if (!el) return;

    const handleScroll = () => {
      if (isDraggingRef.current) return;
      const { maxScroll, scrollLeft } = getMetrics();
      if (maxScroll > 2) {
        const pct = Math.min(100, Math.max(0, (scrollLeft / maxScroll) * 100));
        setScrollProgress(pct);
      }
    };

    el.addEventListener('scroll', handleScroll, { passive: true });

    let ro = null;
    if (typeof ResizeObserver !== 'undefined') {
      ro = new ResizeObserver(() => {
        const { maxScroll, scrollLeft } = getMetrics();
        if (maxScroll > 2) {
          const pct = Math.min(100, Math.max(0, (scrollLeft / maxScroll) * 100));
          setScrollProgress(pct);
          if (el.firstElementChild) {
            el.firstElementChild.style.transform = '';
          }
        }
      });
      ro.observe(el);
    }

    return () => {
      el.removeEventListener('scroll', handleScroll);
      if (ro) ro.disconnect();
    };
  }, [targetRef, getMetrics]);

  // Handle range slider interaction (both onChange and onInput for 60fps tracking)
  const handleSliderChange = (e) => {
    const val = parseFloat(e.target.value);
    setScrollProgress(val);
    applyPosition(val, true);
  };

  const handlePointerDown = () => {
    isDraggingRef.current = true;
  };

  const handlePointerUp = () => {
    isDraggingRef.current = false;
    applyPosition(scrollProgress, false);
  };

  // Step buttons (◀ Slide Left / Slide Right ▶)
  const slideBy = (pixelOffset) => {
    const el = targetRef?.current;
    if (!el) return;
    const { maxScroll, clientWidth } = getMetrics();

    if (maxScroll > 2) {
      el.scrollBy({ left: pixelOffset, behavior: 'smooth' });
    } else {
      const panDistance = Math.max(280, Math.min(600, Math.round(clientWidth * 0.3)));
      const deltaPct = (pixelOffset / panDistance) * 100;
      const newPct = Math.min(100, Math.max(0, scrollProgress + deltaPct));
      setScrollProgress(newPct);
      applyPosition(newPct, false);
    }
  };

  // Jump buttons (Start, Center, End)
  const jumpTo = (pct) => {
    const el = targetRef?.current;
    if (!el) return;
    setScrollProgress(pct);
    const { maxScroll } = getMetrics();

    if (maxScroll > 2) {
      el.scrollTo({ left: (pct / 100) * maxScroll, behavior: 'smooth' });
    } else {
      applyPosition(pct, false);
    }
  };

  return (
    <div className={`sc-section-slider-bar is-active ${compact ? 'compact' : ''}`}>
      <div className="sc-sec-slider-left">
        <button
          type="button"
          className="sc-sec-slide-btn"
          onClick={() => slideBy(-step)}
          disabled={scrollProgress <= 0.5}
          title={`Slide ${label} Left (◀)`}
        >
          <ChevronLeft size={13} />
          <span>Slide Left</span>
        </button>
      </div>

      <div className="sc-sec-slider-center">
        <div className="sc-sec-slider-track-wrap">
          <input
            type="range"
            min="0"
            max="100"
            step="0.5"
            value={scrollProgress}
            onChange={handleSliderChange}
            onInput={handleSliderChange}
            onMouseDown={handlePointerDown}
            onMouseUp={handlePointerUp}
            onTouchStart={handlePointerDown}
            onTouchEnd={handlePointerUp}
            className="sc-sec-range-input"
            title={`Slide ${label} horizontally (${Math.round(scrollProgress)}%)`}
          />
        </div>

        <div className="sc-sec-slider-meta">
          <div className="sc-sec-slider-label">
            <Sliders size={12} color="#38bdf8" />
            <span>
              Slide <strong>{label}</strong>: {Math.round(scrollProgress)}%
            </span>
          </div>

          <div className="sc-sec-jump-group">
            <button
              type="button"
              className="sc-sec-jump-btn"
              onClick={() => jumpTo(0)}
              disabled={scrollProgress <= 0.5}
              title="Jump to Start (Left Edge)"
            >
              Start
            </button>
            <button
              type="button"
              className="sc-sec-jump-btn"
              onClick={() => jumpTo(50)}
              title="Jump to Center"
            >
              Center
            </button>
            <button
              type="button"
              className="sc-sec-jump-btn"
              onClick={() => jumpTo(100)}
              disabled={scrollProgress >= 99.5}
              title="Jump to End (Right Edge)"
            >
              End
            </button>
          </div>
        </div>
      </div>

      <div className="sc-sec-slider-right">
        <button
          type="button"
          className="sc-sec-slide-btn"
          onClick={() => slideBy(step)}
          disabled={scrollProgress >= 99.5}
          title={`Slide ${label} Right (▶)`}
        >
          <span>Slide Right</span>
          <ChevronRight size={13} />
        </button>
      </div>
    </div>
  );
}

// ==============================================================================
// STAN WEINSTEIN SECTOR STAGE 4-QUADRANT ROTATION MATRIX COMPONENTS
// ==============================================================================

function SectorStageTimelineSlider({
  animationStep,
  setAnimationStep,
  maxSteps = 10,
  isPlaying,
  setIsPlaying,
  activeData
}) {
  // Determine current date corresponding to animationStep
  const currentDate = useMemo(() => {
    if (!activeData?.sector_etfs?.length) return null;
    const firstEtf = activeData.sector_etfs[0];
    const tail = firstEtf?.tail || [];
    const idx = Math.min(Math.max(0, animationStep - 1), tail.length - 1);
    return tail[idx]?.date || null;
  }, [activeData, animationStep]);

  const isRealTime = animationStep >= maxSteps;

  return (
    <div className="sc-qtimeline-slider-bar">
      <div className="sc-qtl-controls-left">
        <button
          className="sc-qtl-btn"
          onClick={() => {
            setIsPlaying(false);
            setAnimationStep(1);
          }}
          title="Jump to Inception (Week 1)"
        >
          <SkipBack size={13} />
          <span>Start</span>
        </button>

        <button
          className="sc-qtl-btn"
          onClick={() => {
            setIsPlaying(false);
            setAnimationStep((prev) => Math.max(1, prev - 1));
          }}
          disabled={animationStep <= 1}
          title="Step Back 1 Week"
        >
          ◀ -1 Wk
        </button>

        <button
          className={`sc-qtl-btn sc-qtl-play-btn ${isPlaying ? 'is-playing' : ''}`}
          onClick={() => setIsPlaying(!isPlaying)}
          title={isPlaying ? "Pause Timeline Animation" : "Play Timeline Animation"}
        >
          {isPlaying ? <Pause size={13} /> : <Play size={13} />}
          <span>{isPlaying ? 'Pause' : 'Play Timeline'}</span>
        </button>

        <button
          className="sc-qtl-btn"
          onClick={() => {
            setIsPlaying(false);
            setAnimationStep((prev) => Math.min(maxSteps, prev + 1));
          }}
          disabled={animationStep >= maxSteps}
          title="Step Forward 1 Week"
        >
          +1 Wk ▶
        </button>

        <button
          className={`sc-qtl-btn ${isRealTime ? 'sc-qtl-rt-active' : ''}`}
          onClick={() => {
            setIsPlaying(false);
            setAnimationStep(maxSteps);
          }}
          title="Jump to Real-Time Present"
        >
          <SkipForward size={13} />
          <span>Real-Time</span>
        </button>
      </div>

      <div className="sc-qtl-slider-wrap">
        <div className="sc-qtl-slider-header">
          <div className="sc-qtl-label-group">
            <span className="sc-qtl-title">Historical Rotation Timeline Scrubber</span>
            <span className="sc-qtl-status-pill">
              {isRealTime ? (
                <span className="sc-qtl-badge-rt">⚡ REAL-TIME PRESENT</span>
              ) : (
                <span className="sc-qtl-badge-replay">⏱ HISTORICAL REPLAY (T-{maxSteps - animationStep} WEEKS)</span>
              )}
            </span>
          </div>

          <div className="sc-qtl-date-readout">
            <Calendar size={13} />
            <span className="sc-qtl-week-num">Week {animationStep} of {maxSteps}</span>
            {currentDate && <span className="sc-qtl-date-tag">{currentDate}</span>}
          </div>
        </div>

        <div className="sc-qtl-range-container">
          <input
            type="range"
            min="1"
            max={maxSteps}
            value={animationStep}
            onChange={(e) => {
              setIsPlaying(false);
              setAnimationStep(Number(e.target.value));
            }}
            className="sc-qtl-range-input"
          />
          <div className="sc-qtl-ticks">
            {Array.from({ length: maxSteps }, (_, i) => i + 1).map((stepNum) => (
              <span
                key={stepNum}
                className={`sc-qtl-tick ${stepNum === animationStep ? 'active' : ''}`}
                onClick={() => {
                  setIsPlaying(false);
                  setAnimationStep(stepNum);
                }}
              >
                {stepNum === 1 ? 'W1' : stepNum === maxSteps ? 'Now' : `W${stepNum}`}
              </span>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}

function SectorStageQuadrantChart({
  data,
  activeFilter = 'ALL',
  hoveredTicker,
  setHoveredTicker,
  selectedTicker,
  setSelectedTicker,
  animationStep = 10,
  mode = 'stage',
  isDrilldown = false,
  onDrilldown
}) {
  const bounds = data?.bounds || { max_abs_x: 16, max_abs_y: 12 };
  const maxAbsX = Math.max(bounds.max_abs_x || 16, 10);
  const maxAbsY = Math.max(bounds.max_abs_y || 12, 8);

  // SVG coordinate canvas constants (980x660 with generous margins to avoid right-edge clipping)
  const ox = 490; // Center X
  const oy = 330; // Center Y
  const halfW = 390;
  const halfH = 260;

  const scaleX = (x) => ox + ((Number(x) || 0) / maxAbsX) * halfW;
  const scaleY = (y) => oy - ((Number(y) || 0) / maxAbsY) * halfH;

  const filteredEtfs = useMemo(() => {
    const list = data?.sector_etfs || [];
    if (!activeFilter || activeFilter === 'ALL') return list;
    const filterUpper = activeFilter.toUpperCase();
    return list.filter((e) => {
      // In drilldown mode, always keep the ETF anchor visible for reference!
      if (e.is_etf_anchor) return true;

      const cat = (e.category || '').toUpperCase();
      const themeId = (e.theme_id || '').toUpperCase();
      const currentQuad = Number(e.current_quadrant);
      const quadShort = (e.current_quadrant_short || '').toUpperCase();

      if (filterUpper === 'STAGE2') return currentQuad === 2 || quadShort.includes('STAGE 2');
      if (filterUpper === 'STAGE1') return currentQuad === 1 || quadShort.includes('STAGE 1');
      if (filterUpper === 'STAGE3') return currentQuad === 3 || quadShort.includes('STAGE 3');
      if (filterUpper === 'STAGE4') return currentQuad === 4 || quadShort.includes('STAGE 4');

      if (filterUpper === 'SECTORS') return cat === 'SECTORS' || cat === 'GROWTH' || cat === 'CYCLICAL' || cat === 'DEFENSIVE' || cat === 'SENSITIVE';
      if (filterUpper === 'THEMATIC') return cat === 'THEMATIC';
      return cat === filterUpper || themeId === filterUpper;
    });
  }, [data, activeFilter]);

  return (
    <div className="sc-qchart-svg-wrap">
      <svg
        viewBox="0 0 980 660"
        className="sc-qchart-svg"
        preserveAspectRatio="xMidYMid meet"
      >
        <defs>
          <radialGradient id="qPulseGrad" cx="50%" cy="50%" r="50%">
            <stop offset="0%" stopColor="#38bdf8" stopOpacity="0.8" />
            <stop offset="100%" stopColor="#38bdf8" stopOpacity="0" />
          </radialGradient>
          <filter id="qGlowFilter" x="-20%" y="-20%" width="140%" height="140%">
            <feGaussianBlur stdDeviation="3" result="blur" />
            <feComposite in="SourceGraphic" in2="blur" operator="over" />
          </filter>
        </defs>

        {/* 4 Quadrants Shaded Zones */}
        {/* Q1 (Top-Right): Stage 2 (Advancing / Markup) */}
        <rect
          x={ox}
          y={oy - halfH}
          width={halfW}
          height={halfH}
          fill="rgba(16, 185, 129, 0.04)"
          stroke="rgba(16, 185, 129, 0.2)"
          strokeDasharray="4 4"
        />
        <g transform={`translate(${ox + 16}, ${oy - halfH + 26})`}>
          <text fill="#10b981" fontSize="12.5" fontWeight="800" letterSpacing="0.06em">
            STAGE 2: ADVANCING (MARKUP) 🚀
          </text>
          <text y="16" fill="#34d399" fontSize="10" opacity="0.75" fontWeight="500">
            Price &gt; 30W-SMA • Upward Slope • Bullish Leadership
          </text>
        </g>

        {/* Q2 (Bottom-Right): Stage 3 (Distribution / Topping) */}
        <rect
          x={ox}
          y={oy}
          width={halfW}
          height={halfH}
          fill="rgba(236, 72, 153, 0.04)"
          stroke="rgba(236, 72, 153, 0.2)"
          strokeDasharray="4 4"
        />
        <g transform={`translate(${ox + 16}, ${oy + halfH - 26})`}>
          <text fill="#ec4899" fontSize="12.5" fontWeight="800" letterSpacing="0.06em">
            STAGE 3: TOPPING (DISTRIBUTION) ⚠️
          </text>
          <text y="16" fill="#f472b6" fontSize="10" opacity="0.75" fontWeight="500">
            Price High • Decelerating Momentum • Distribution Churn
          </text>
        </g>

        {/* Q3 (Bottom-Left): Stage 4 (Declining / Markdown) */}
        <rect
          x={ox - halfW}
          y={oy}
          width={halfW}
          height={halfH}
          fill="rgba(239, 68, 68, 0.04)"
          stroke="rgba(239, 68, 68, 0.2)"
          strokeDasharray="4 4"
        />
        <g transform={`translate(${ox - halfW + 16}, ${oy + halfH - 26})`}>
          <text fill="#ef4444" fontSize="12.5" fontWeight="800" letterSpacing="0.06em">
            STAGE 4: DECLINING (MARKDOWN) 🔻
          </text>
          <text y="16" fill="#f87171" fontSize="10" opacity="0.75" fontWeight="500">
            Price &lt; 30W-SMA • Downward Slope • Strict Capital Avoidance
          </text>
        </g>

        {/* Q4 (Top-Left): Stage 1 (Accumulation / Basing) */}
        <rect
          x={ox - halfW}
          y={oy - halfH}
          width={halfW}
          height={halfH}
          fill="rgba(139, 92, 246, 0.04)"
          stroke="rgba(139, 92, 246, 0.2)"
          strokeDasharray="4 4"
        />
        <g transform={`translate(${ox - halfW + 16}, ${oy - halfH + 26})`}>
          <text fill="#8b5cf6" fontSize="12.5" fontWeight="800" letterSpacing="0.06em">
            STAGE 1: ACCUMULATION (BASING) 🔄
          </text>
          <text y="16" fill="#a78bfa" fontSize="10" opacity="0.75" fontWeight="500">
            Bottom Consolidation • Momentum Curling Up • Pre-Breakout Watch
          </text>
        </g>

        {/* Concentric Distance Reference Ellipses */}
        {[0.35, 0.7, 1.0].map((ratio, idx) => (
          <ellipse
            key={`guide-${idx}`}
            cx={ox}
            cy={oy}
            rx={halfW * ratio}
            ry={halfH * ratio}
            fill="none"
            stroke="rgba(255, 255, 255, 0.05)"
            strokeDasharray="3 3"
          />
        ))}

        {/* Center Crosshair Axes */}
        <line
          x1={ox - halfW - 10}
          y1={oy}
          x2={ox + halfW + 10}
          y2={oy}
          stroke="#475569"
          strokeWidth="1.5"
          strokeDasharray="4 4"
        />
        <line
          x1={ox}
          y1={oy - halfH - 10}
          x2={ox}
          y2={oy + halfH + 10}
          stroke="#475569"
          strokeWidth="1.5"
          strokeDasharray="4 4"
        />

        {/* Center Origin Mark */}
        <circle cx={ox} cy={oy} r="4.5" fill="#94a3b8" />
        <text x={ox + 8} y={oy - 8} fill="#64748b" fontSize="9.5" fontWeight="700">
          SPY Benchmark Parity (0, 0)
        </text>

        {/* Dynamic Axis Titles */}
        <text
          x={ox + halfW - 10}
          y={oy - 10}
          textAnchor="end"
          fill="#94a3b8"
          fontSize="10"
          fontWeight="700"
        >
          {mode === 'stage' ? '+ Distance to 30W-SMA (%) ➔' : '+ Mansfield RS Ratio vs SPY ➔'}
        </text>
        <text
          x={ox - halfW + 10}
          y={oy - 10}
          textAnchor="start"
          fill="#94a3b8"
          fontSize="10"
          fontWeight="700"
        >
          {mode === 'stage' ? '⬅ - Distance to 30W-SMA (%)' : '⬅ - Mansfield RS Ratio'}
        </text>
        <text
          x={ox + 10}
          y={oy - halfH + 15}
          textAnchor="start"
          fill="#94a3b8"
          fontSize="10"
          fontWeight="700"
        >
          {mode === 'stage' ? '⬆ + Velocity / 30W Slope (%)' : '⬆ + Relative Strength Momentum (%)'}
        </text>
        <text
          x={ox + 10}
          y={oy + halfH - 15}
          textAnchor="start"
          fill="#94a3b8"
          fontSize="10"
          fontWeight="700"
        >
          {mode === 'stage' ? '⬇ - Decelerating Velocity / Slope' : '⬇ - Decelerating RS Momentum'}
        </text>

        {/* Sector Movement Arcs (Tail and Head) */}
        {filteredEtfs.map((e) => {
          const rawTrail = e.tail || [];
          const maxIdx = Math.min(rawTrail.length, animationStep || rawTrail.length);
          const pts = rawTrail.slice(0, maxIdx);
          if (pts.length < 2) return null;

          const isHovered = hoveredTicker === e.ticker;
          const isSelected = selectedTicker === e.ticker;
          const isHighlight = isHovered || isSelected;
          const isDimmed = Boolean(hoveredTicker && !isHighlight);
          const isAnchor = Boolean(e.is_etf_anchor);

          // Build smooth trajectory path
          let pathD = `M ${scaleX(pts[0].x)},${scaleY(pts[0].y)}`;
          for (let i = 1; i < pts.length; i++) {
            const p0 = pts[i - 1];
            const p1 = pts[i];
            const mx = (scaleX(p0.x) + scaleX(p1.x)) / 2;
            const my = (scaleY(p0.y) + scaleY(p1.y)) / 2;
            pathD += ` Q ${scaleX(p0.x)},${scaleY(p0.y)} ${mx},${my}`;
          }
          const last = pts[pts.length - 1];
          pathD += ` L ${scaleX(last.x)},${scaleY(last.y)}`;

          // Head velocity vector
          const prevPt = pts[pts.length - 2];
          const hx = scaleX(last.x);
          const hy = scaleY(last.y);
          const px = scaleX(prevPt.x);
          const py = scaleY(prevPt.y);

          const vx = hx - px;
          const vy = hy - py;
          const vlen = Math.sqrt(vx * vx + vy * vy) || 1;
          const ux = vx / vlen;
          const uy = vy / vlen;

          // Directional arrow protruding from head
          const arrowTipX = hx + ux * (isAnchor ? 26 : 22);
          const arrowTipY = hy + uy * (isAnchor ? 26 : 22);
          const leftBarbX = arrowTipX - ux * 9 - uy * 5;
          const leftBarbY = arrowTipY - uy * 9 + ux * 5;
          const rightBarbX = arrowTipX - ux * 9 + uy * 5;
          const rightBarbY = arrowTipY - uy * 9 - ux * 5;

          const strokeCol = isAnchor ? '#f59e0b' : (e.color || '#38bdf8');

          return (
            <g
              key={e.ticker}
              className={`sc-arc-group ${isHighlight ? 'is-highlight' : ''}`}
              filter={isHighlight ? 'url(#qGlowFilter)' : undefined}
            >
              {/* Movement Arc Trail Line */}
              <path
                d={pathD}
                stroke={strokeCol}
                strokeWidth={isAnchor ? (isHighlight ? 5.5 : 3.8) : (isHighlight ? 4.5 : 2.5)}
                strokeOpacity={isDimmed ? 0.15 : isHighlight ? 1 : 0.8}
                strokeDasharray={isAnchor ? '6 3' : undefined}
                fill="none"
                strokeLinecap="round"
                strokeLinejoin="round"
              />

              {/* Trail Checkpoints along Arc (Fading Tail) */}
              {pts.map((p, pIdx) => {
                if (pIdx === pts.length - 1) return null; // Head drawn separately
                const dotR = isAnchor ? 4 : (isHighlight ? 3.5 : 2 + (pIdx / pts.length) * 2);
                const dotOp = isDimmed ? 0.12 : 0.25 + (pIdx / pts.length) * 0.7;
                return (
                  <circle
                    key={`pt-${e.ticker}-${pIdx}`}
                    cx={scaleX(p.x)}
                    cy={scaleY(p.y)}
                    r={dotR}
                    fill={strokeCol}
                    opacity={dotOp}
                    cursor="pointer"
                    onMouseEnter={() => setHoveredTicker(e.ticker)}
                    onMouseLeave={() => setHoveredTicker(null)}
                    onClick={() => setSelectedTicker(e.ticker)}
                  >
                    <title>{`${e.ticker} (${p.date}): Close $${p.close}, X=${p.x}%, Y=${p.y}%`}</title>
                  </circle>
                );
              })}

              {/* Head Directional Arrow */}
              <line
                x1={hx}
                y1={hy}
                x2={arrowTipX}
                y2={arrowTipY}
                stroke={strokeCol}
                strokeWidth={isHighlight ? 3.5 : 2}
                opacity={isDimmed ? 0.25 : 1}
              />
              <polygon
                points={`${arrowTipX},${arrowTipY} ${leftBarbX},${leftBarbY} ${rightBarbX},${rightBarbY}`}
                fill={strokeCol}
                opacity={isDimmed ? 0.25 : 1}
              />

              {/* Anchor Target Ring */}
              {isAnchor && (
                <circle
                  cx={hx}
                  cy={hy}
                  r={isHighlight ? 20 : 16}
                  fill="none"
                  stroke="#f59e0b"
                  strokeWidth="2"
                  strokeDasharray="4 2"
                  opacity={0.8}
                />
              )}

              {/* Head Outer Pulse Ring */}
              <circle
                cx={hx}
                cy={hy}
                r={isHighlight ? 15 : 9}
                fill={strokeCol}
                opacity={isHighlight ? 0.45 : 0.22}
                className={isHighlight ? 'sc-arc-head-pulse' : ''}
              />

              {/* Head Core Circle */}
              <circle
                cx={hx}
                cy={hy}
                r={isAnchor ? (isHighlight ? 8 : 6.5) : (isHighlight ? 6.5 : 5)}
                fill={strokeCol}
                stroke="#ffffff"
                strokeWidth={isHighlight ? 2.5 : 1.5}
                cursor="pointer"
                onMouseEnter={() => setHoveredTicker(e.ticker)}
                onMouseLeave={() => setHoveredTicker(null)}
                onClick={() => setSelectedTicker(e.ticker)}
                onDoubleClick={() => {
                  if (!isDrilldown && onDrilldown) {
                    onDrilldown(e.ticker);
                  }
                }}
              />

              {/* Ticker Name Badge Pill with Smart Edge Boundary Flipping */}
              {(() => {
                const pillWidth = isAnchor ? 72 : 46;
                const isNearRightEdge = hx > (ox + halfW - 40);
                const isNearTopEdge = hy < (oy - halfH + 35);
                const badgeOffsetX = isNearRightEdge ? -(pillWidth + 10) : (ux >= 0 ? 12 : -(pillWidth + 8));
                const badgeOffsetY = isNearTopEdge ? 18 : (uy >= 0 ? -16 : 14);

                return (
                  <g
                    transform={`translate(${hx + badgeOffsetX}, ${hy + badgeOffsetY})`}
                    cursor="pointer"
                    onMouseEnter={() => setHoveredTicker(e.ticker)}
                    onMouseLeave={() => setHoveredTicker(null)}
                    onClick={() => setSelectedTicker(e.ticker)}
                    onDoubleClick={() => {
                      if (!isDrilldown && onDrilldown) {
                        onDrilldown(e.ticker);
                      }
                    }}
                  >
                    <rect
                      x="-4"
                      y="-12"
                      width={pillWidth}
                      height="18"
                      rx="5"
                      fill="#090e1a"
                      stroke={strokeCol}
                      strokeWidth={isHighlight ? 2.2 : (isAnchor ? 1.8 : 1.2)}
                      opacity={isDimmed ? 0.25 : 0.95}
                    />
                    <text
                      x={pillWidth / 2 - 4}
                      y="1"
                      textAnchor="middle"
                      fill={isAnchor ? '#f59e0b' : '#ffffff'}
                      fontSize="10"
                      fontWeight="800"
                      fontFamily="monospace"
                      opacity={isDimmed ? 0.25 : 1}
                    >
                      {isAnchor ? `★ ${e.ticker}` : e.ticker}
                    </text>
                  </g>
                );
              })()}
            </g>
          );
        })}
      </svg>
    </div>
  );
}

function SectorStageHudCard({
  etf,
  onOpenAnalysis,
  isDrilldown = false,
  onDrilldown,
  onBackToMacro,
  animationStep,
  quadrantLookback = 10
}) {
  if (!etf) {
    return (
      <div className="sc-qhud-card">
        <div className="sc-qhud-title-wrap">
          <span className="sc-qhud-name">Hover or select an asset on the chart</span>
        </div>
      </div>
    );
  }

  const rawTrail = etf.tail || [];
  const hasHistoricalData = rawTrail.length > 0;
  const histIdx = Math.min(Math.max(0, (animationStep || quadrantLookback) - 1), rawTrail.length - 1);
  const histPt = hasHistoricalData ? rawTrail[histIdx] : null;
  const isHistorical = animationStep < quadrantLookback && histPt;

  const displayPrice = isHistorical ? histPt.close : (etf.current_price || histPt?.close || 0);
  const displayDist = isHistorical ? (histPt.dist_ma30_pct ?? histPt.x) : etf.dist_ma30_pct;
  const displaySlope = isHistorical ? (histPt.ma30_slope_pct ?? histPt.y) : etf.ma30_slope_pct;
  const displayRS = isHistorical ? histPt.mansfield_rs : etf.mansfield_rs;
  const badgeColor = etf.quadrant_color || '#10b981';

  return (
    <div className="sc-qhud-card">
      <div className="sc-qhud-header">
        <div>
          <div className="sc-qhud-title-wrap">
            <span className="sc-qhud-ticker">{etf.ticker}</span>
            <span className="sc-qhud-name">{etf.name}</span>
          </div>
          <div style={{ marginTop: '0.25rem', display: 'flex', gap: '0.4rem', alignItems: 'center' }}>
            <span
              style={{
                fontSize: '0.68rem',
                fontWeight: 700,
                padding: '0.15rem 0.45rem',
                borderRadius: '4px',
                background: etf.is_etf_anchor ? 'rgba(245, 158, 11, 0.2)' : 'rgba(255,255,255,0.08)',
                color: etf.is_etf_anchor ? '#f59e0b' : '#cbd5e1',
                border: etf.is_etf_anchor ? '1px solid rgba(245, 158, 11, 0.4)' : undefined
              }}
            >
              {etf.is_etf_anchor ? '★ ETF ANCHOR' : (etf.theme || etf.category || 'Holding')}
            </span>
            <span style={{ fontSize: '0.78rem', color: '#94a3b8', fontFamily: 'monospace' }}>
              ${Number(displayPrice || 0).toFixed(2)}
            </span>
            {isHistorical && histPt?.date && (
              <span style={{ fontSize: '0.68rem', color: '#f59e0b', fontFamily: 'monospace', fontWeight: 700 }}>
                ({histPt.date})
              </span>
            )}
          </div>
        </div>

        <div
          className="sc-qhud-stage-badge"
          style={{ background: `${badgeColor}22`, border: `1px solid ${badgeColor}66`, color: badgeColor }}
        >
          <Activity size={14} />
          <span>{isHistorical && histPt?.quadrant_name ? histPt.quadrant_name : (etf.sub_stage ? `Stage ${etf.sub_stage}` : etf.current_quadrant_short)}</span>
        </div>
      </div>

      {/* Movement Transition Banner */}
      <div className="sc-qhud-transition-box">
        <div className="sc-qhud-trans-label">
          {isHistorical ? `Movement at Week ${animationStep}` : 'Rotational Movement Trajectory'}
        </div>
        <div className="sc-qhud-trans-val">
          <span style={{ fontSize: '1.2rem' }}>{etf.heading_arrow || '↗'}</span>
          <span>{etf.transition_path}</span>
        </div>
        <div style={{ fontSize: '0.72rem', color: '#94a3b8', marginTop: '0.25rem' }}>
          Heading: {etf.heading_desc} • Speed: {etf.velocity}%
        </div>
      </div>

      {/* 4 Quantitative Metrics */}
      <div className="sc-qhud-stats-grid">
        <div className="sc-qhud-stat-box">
          <div className="sc-qhud-stat-label">Dist to 30W-SMA</div>
          <div
            className="sc-qhud-stat-val"
            style={{ color: (displayDist || 0) >= 0 ? '#10b981' : '#ef4444' }}
          >
            {(displayDist || 0) >= 0 ? '+' : ''}{displayDist}%
          </div>
        </div>

        <div className="sc-qhud-stat-box">
          <div className="sc-qhud-stat-label">30W-SMA Slope</div>
          <div
            className="sc-qhud-stat-val"
            style={{ color: (displaySlope || 0) >= 0 ? '#10b981' : '#ef4444' }}
          >
            {(displaySlope || 0) >= 0 ? '+' : ''}{displaySlope}%
          </div>
        </div>

        <div className="sc-qhud-stat-box">
          <div className="sc-qhud-stat-label">Mansfield RS</div>
          <div
            className="sc-qhud-stat-val"
            style={{ color: (displayRS || 0) >= 0 ? '#10b981' : '#ef4444' }}
          >
            {(displayRS || 0) >= 0 ? '+' : ''}{displayRS}
          </div>
        </div>

        <div className="sc-qhud-stat-box">
          <div className="sc-qhud-stat-label">Phase Velocity</div>
          <div className="sc-qhud-stat-val" style={{ color: '#38bdf8' }}>
            {etf.velocity}% / bar
          </div>
        </div>
      </div>

      {/* Action Directive */}
      {etf.action_directive && (
        <div className="sc-qhud-action-box">
          <div className="sc-qhud-action-title">Stan Weinstein Directive</div>
          <div className="sc-qhud-action-text">{etf.action_directive}</div>
        </div>
      )}

      {/* Action Buttons: Drilldown into Stocks + Single Stock Analysis */}
      <div className="sc-qhud-actions-wrap" style={{ marginTop: 'auto', display: 'flex', flexDirection: 'column', gap: '0.5rem' }}>
        {!isDrilldown && onDrilldown && (
          <button
            className="sc-qhud-drilldown-btn"
            onClick={() => onDrilldown(etf.ticker)}
            title={`Open 4-Quadrant Matrix for ${etf.ticker} and its constituent stocks`}
          >
            <Layers size={14} />
            <span>Open {etf.ticker} Stocks Quadrant ➔</span>
          </button>
        )}

        <div style={{ display: 'flex', gap: '0.5rem' }}>
          <button
            className={isDrilldown ? "sc-btn-primary" : "sc-btn-secondary"}
            style={{ flex: 1, padding: '0.6rem 0.8rem', fontSize: '0.8rem' }}
            onClick={() => onOpenAnalysis(etf.ticker)}
          >
            <ExternalLink size={13} />
            <span>{etf.is_etf_anchor ? `${etf.ticker} Dossier` : `Analyze ${etf.ticker}`}</span>
          </button>

          {isDrilldown && onBackToMacro && (
            <button
              className="sc-qhud-back-btn"
              onClick={onBackToMacro}
              title="Return to Macro Sectors & Themes"
            >
              <ArrowLeft size={14} />
              <span>Macro</span>
            </button>
          )}
        </div>
      </div>
    </div>
  );
}

function SectorStageTransitionRadar({
  transitions = {},
  sectorEtfs = [],
  selectedTicker,
  onSelectEtf,
  isDrilldown = false,
  onDrilldown
}) {
  const radarScrollRef = useRef(null);

  const etfMap = useMemo(() => {
    const map = {};
    sectorEtfs.forEach((e) => {
      map[e.ticker] = e;
    });
    return map;
  }, [sectorEtfs]);

  const cards = [
    {
      title: 'Rotating into Stage 2 (Markup)',
      key: 'entering_stage_2',
      color: '#10b981',
      className: 'stage-2-card',
      icon: '🚀',
      desc: 'Expanding momentum above 30W-SMA'
    },
    {
      title: 'Weakening into Stage 3 (Distribution)',
      key: 'entering_stage_3',
      color: '#ec4899',
      className: 'stage-3-card',
      icon: '⚠️',
      desc: 'Decelerating velocity, distribution churn'
    },
    {
      title: 'Lagging in Stage 4 (Markdown)',
      key: 'entering_stage_4',
      color: '#ef4444',
      className: 'stage-4-card',
      icon: '🔻',
      desc: 'Below declining 30W-SMA, strict avoid'
    },
    {
      title: 'Basing in Stage 1 (Accumulation)',
      key: 'entering_stage_1',
      color: '#8b5cf6',
      className: 'stage-1-card',
      icon: '🔄',
      desc: 'Bottoming out, velocity curling up'
    }
  ];

  return (
    <div className="sc-qradar-container">
      <div className="sc-qradar-title-wrap">
        <div className="sc-qradar-title">
          <Compass size={18} color="#38bdf8" />
          <span>Real-Time Stage Transition Radar</span>
        </div>
        <span style={{ fontSize: '0.75rem', color: '#64748b' }}>
          {isDrilldown
            ? 'Dynamic stage migration for constituent stock holdings (scrubbed live by timeline slider)'
            : 'Tracking rotational migration vectors across all 12 sector groups (scrubbed live by timeline slider)'}
        </span>
      </div>

      <div className="sc-qscroll-container" ref={radarScrollRef}>
        <div className="sc-qradar-grid">
          {cards.map((c) => {
            const tickers = transitions[c.key] || [];
            return (
              <div key={c.key} className={`sc-qradar-card ${c.className}`}>
                <div className="sc-qrc-header">
                  <span className="sc-qrc-label" style={{ color: c.color }}>
                    {c.icon} {c.title}
                  </span>
                  <span className="sc-qrc-count">{tickers.length}</span>
                </div>

                <div className="sc-qrc-pills">
                  {tickers.length === 0 ? (
                    <span style={{ fontSize: '0.72rem', color: '#64748b', fontStyle: 'italic' }}>
                      None in this regime
                    </span>
                  ) : (
                    tickers.map((sym) => {
                      const e = etfMap[sym];
                      const isSel = selectedTicker === sym;
                      return (
                        <button
                          key={sym}
                          className="sc-qrc-pill"
                          style={{
                            borderColor: isSel ? c.color : undefined,
                            background: isSel ? `${c.color}22` : undefined
                          }}
                          onClick={() => onSelectEtf(sym)}
                          onDoubleClick={() => {
                            if (!isDrilldown && onDrilldown) {
                              onDrilldown(sym);
                            }
                          }}
                          title={!isDrilldown ? `Click to inspect, Double-click to open ${sym} stocks quadrant` : `Click to inspect ${sym}`}
                        >
                          <span style={{ color: e?.color || '#f8fafc' }}>{sym}</span>
                          <span className="sc-qrc-pill-arrow" style={{ color: c.color }}>
                            {e?.heading_arrow || '➔'}
                          </span>
                        </button>
                      );
                    })
                  )}
                </div>
              </div>
            );
          })}
        </div>
      </div>

      {/* Horizontal Slider directly under Real-Time Stage Transition Radar Section */}
      <SectionHorizontalSlider targetRef={radarScrollRef} label="Stage Transition Radar Cards" step={240} />
    </div>
  );
}

function SectorStageLeaderboardTable({
  sectorEtfs = [],
  activeFilter = 'ALL',
  selectedTicker,
  onSelectEtf,
  onOpenAnalysis,
  isDrilldown = false,
  drilldownEtf = null,
  onDrilldown,
  onBackToMacro
}) {
  const tableScrollRef = useRef(null);

  const filteredEtfs = useMemo(() => {
    if (!activeFilter || activeFilter === 'ALL') return sectorEtfs;
    const filterUpper = activeFilter.toUpperCase();
    return sectorEtfs.filter((e) => {
      if (e.is_etf_anchor) return true;
      const cat = (e.category || '').toUpperCase();
      const themeId = (e.theme_id || '').toUpperCase();
      const currentQuad = Number(e.current_quadrant);
      const quadShort = (e.current_quadrant_short || '').toUpperCase();

      if (filterUpper === 'STAGE2') return currentQuad === 2 || quadShort.includes('STAGE 2');
      if (filterUpper === 'STAGE1') return currentQuad === 1 || quadShort.includes('STAGE 1');
      if (filterUpper === 'STAGE3') return currentQuad === 3 || quadShort.includes('STAGE 3');
      if (filterUpper === 'STAGE4') return currentQuad === 4 || quadShort.includes('STAGE 4');

      if (filterUpper === 'SECTORS') return cat === 'SECTORS' || cat === 'GROWTH' || cat === 'CYCLICAL' || cat === 'DEFENSIVE' || cat === 'SENSITIVE';
      if (filterUpper === 'THEMATIC') return cat === 'THEMATIC';
      return cat === filterUpper || themeId === filterUpper;
    });
  }, [sectorEtfs, activeFilter]);

  return (
    <div className="sc-qtable-card">
      <div className="sc-qtable-header-wrap">
        <div>
          <h4>
            <BarChart2 size={18} color="#38bdf8" />
            <span>
              {isDrilldown
                ? `${drilldownEtf} Constituent Stocks Stage Rotation Leaderboard`
                : 'Sector & Thematic ETF Stage Rotation Matrix Leaderboard'}
            </span>
          </h4>
          <span style={{ fontSize: '0.74rem', color: '#64748b' }}>
            {isDrilldown
              ? `Ranked by Weinstein Stage & Velocity • Showing ${filteredEtfs.length} of ${sectorEtfs.length} Basket Holdings`
              : `Ranked by Weinstein Stage & Rotational Velocity • Showing ${filteredEtfs.length} of ${sectorEtfs.length} ETFs`}
          </span>
        </div>

        {isDrilldown && onBackToMacro && (
          <button
            className="sc-qdrilldown-back-btn"
            onClick={onBackToMacro}
            title="Return to Macro Sectors"
            style={{ padding: '0.35rem 0.75rem', fontSize: '0.75rem' }}
          >
            <ArrowLeft size={14} />
            <span>Back to All Sectors</span>
          </button>
        )}
      </div>

      <div className="sc-qtable-scroll" ref={tableScrollRef}>
        <table className="sc-qtable">
          <thead>
            <tr>
              <th>{isDrilldown ? 'Constituent Stock / Symbol' : 'Sector / Theme ETF'}</th>
              <th>{isDrilldown ? 'Role / Group' : 'Theme / Sector'}</th>
              <th>Current Stage</th>
              <th>Quadrant</th>
              <th>Trajectory Vector</th>
              <th>Transition Status</th>
              <th>Dist to 30W-SMA</th>
              <th>30W Slope</th>
              <th>Mansfield RS</th>
              <th>Action Directive</th>
              <th>Actions</th>
            </tr>
          </thead>
          <tbody>
            {filteredEtfs.map((e) => {
              const isSel = selectedTicker === e.ticker;
              const isAnchor = Boolean(e.is_etf_anchor);
              return (
                <tr
                  key={e.ticker}
                  style={{
                    background: isSel
                      ? 'rgba(56, 189, 248, 0.08)'
                      : isAnchor
                      ? 'rgba(245, 158, 11, 0.06)'
                      : undefined,
                    cursor: 'pointer'
                  }}
                  onClick={() => onSelectEtf(e.ticker)}
                >
                  <td>
                    <div className="sc-qtable-sym-cell">
                      <span
                        style={{
                          width: '10px',
                          height: '10px',
                          borderRadius: '50%',
                          background: isAnchor ? '#f59e0b' : (e.color || '#38bdf8'),
                          display: 'inline-block'
                        }}
                      />
                      <div>
                        <div style={{ display: 'flex', alignItems: 'center', gap: '0.4rem' }}>
                          <span className="sc-qtable-ticker">{e.ticker}</span>
                          {isAnchor && (
                            <span
                              style={{
                                fontSize: '0.62rem',
                                padding: '0.1rem 0.35rem',
                                borderRadius: '4px',
                                background: '#f59e0b22',
                                color: '#f59e0b',
                                border: '1px solid #f59e0b66',
                                fontWeight: 800
                              }}
                            >
                              ANCHOR
                            </span>
                          )}
                        </div>
                        <div className="sc-qtable-name">{e.name}</div>
                      </div>
                    </div>
                  </td>

                  <td>
                    <span
                      style={{
                        fontSize: '0.7rem',
                        fontWeight: 700,
                        padding: '0.15rem 0.45rem',
                        borderRadius: '4px',
                        background: 'rgba(255,255,255,0.06)',
                        color: '#cbd5e1'
                      }}
                    >
                      {e.theme || e.category}
                    </span>
                  </td>

                  <td>
                    <span
                      style={{
                        padding: '0.2rem 0.55rem',
                        borderRadius: '6px',
                        fontSize: '0.74rem',
                        fontWeight: 800,
                        background: `${e.quadrant_color || '#10b981'}22`,
                        color: e.quadrant_color || '#10b981',
                        border: `1px solid ${e.quadrant_color || '#10b981'}55`
                      }}
                    >
                      {e.sub_stage ? `Stage ${e.sub_stage}` : e.current_quadrant_short}
                    </span>
                  </td>

                  <td style={{ fontWeight: 600, color: '#e2e8f0' }}>
                    {e.current_quadrant_short}
                  </td>

                  <td>
                    <span style={{ fontWeight: 800, color: e.quadrant_color || '#38bdf8', marginRight: '0.35rem' }}>
                      {e.heading_arrow || '➔'}
                    </span>
                    <span style={{ fontSize: '0.74rem', color: '#94a3b8' }}>
                      {e.heading_desc} ({e.velocity}%)
                    </span>
                  </td>

                  <td style={{ fontWeight: 700, color: '#38bdf8' }}>
                    {e.transition_path}
                  </td>

                  <td
                    style={{
                      fontFamily: 'monospace',
                      fontWeight: 700,
                      color: e.dist_ma30_pct >= 0 ? '#10b981' : '#ef4444'
                    }}
                  >
                    {e.dist_ma30_pct >= 0 ? '+' : ''}{e.dist_ma30_pct}%
                  </td>

                  <td
                    style={{
                      fontFamily: 'monospace',
                      fontWeight: 700,
                      color: e.ma30_slope_pct >= 0 ? '#10b981' : '#ef4444'
                    }}
                  >
                    {e.ma30_slope_pct >= 0 ? '+' : ''}{e.ma30_slope_pct}%
                  </td>

                  <td
                    style={{
                      fontFamily: 'monospace',
                      fontWeight: 700,
                      color: e.mansfield_rs >= 0 ? '#10b981' : '#ef4444'
                    }}
                  >
                    {e.mansfield_rs >= 0 ? '+' : ''}{e.mansfield_rs}
                  </td>

                  <td style={{ fontSize: '0.74rem', color: '#cbd5e1' }}>
                    {e.action_directive || 'N/A'}
                  </td>

                  <td>
                    <div style={{ display: 'flex', gap: '0.35rem', alignItems: 'center' }}>
                      {!isDrilldown && onDrilldown && (
                        <button
                          className="sc-qtable-action-drill-btn"
                          title={`Drilldown into ${e.ticker} and its constituent stocks`}
                          onClick={(evt) => {
                            evt.stopPropagation();
                            onDrilldown(e.ticker);
                          }}
                        >
                          <Layers size={11} />
                          <span>Stocks</span>
                        </button>
                      )}
                      <button
                        className="sc-qtable-action-btn"
                        onClick={(evt) => {
                          evt.stopPropagation();
                          onOpenAnalysis(e.ticker);
                        }}
                      >
                        Analyze
                      </button>
                    </div>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      {/* Horizontal Slider directly under Sector Rotation Leaderboard Table Section */}
      <SectionHorizontalSlider targetRef={tableScrollRef} label="Sector Rotation Leaderboard Table" step={240} />
    </div>
  );
}

