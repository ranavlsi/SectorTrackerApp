import React, { useState, useEffect, useMemo } from 'react';
import './LiveAgentsDashboard.css';
import {
  Brain, Zap, Globe, TrendingUp, TrendingDown, ShieldCheck,
  Activity, Search, RefreshCw, Layers, Crosshair, Sparkles,
  Shield, AlertTriangle, MessageSquare, Radio, ChevronDown,
  ChevronUp, Clock, Compass, Award, Send, Bot, Flame,
  Bell, Pin, Archive, CheckCircle2, SlidersHorizontal, Eye
} from 'lucide-react';

export default function LiveAgentsDashboard({ initialTicker = 'NVDA' }) {
  const [workspaceMode, setWorkspaceMode] = useState('council_tracker'); // 'council_tracker' | 'alerts_rules' | 'scorecard' | 'deep_dive'
  const [ticker, setTicker] = useState((initialTicker || 'NVDA').toUpperCase());
  const [searchInput, setSearchInput] = useState('');
  const [activeTab, setActiveTab] = useState('overview'); // 'overview' | 'ask_council' | 'confluence' | 'whale_flow' | 'social_feed'
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [dispatching, setDispatching] = useState(false);
  const [dispatchSuccess, setDispatchSuccess] = useState(false);
  const [expandedTelemetry, setExpandedTelemetry] = useState({});
  const [showScannerStrip, setShowScannerStrip] = useState(true);

  // Council Tracker, Alerts & Scorecard state
  const [ledger, setLedger] = useState(null);
  const [councilLoading, setCouncilLoading] = useState(false);
  const [sweeping, setSweeping] = useState(false);
  const [autoPoll, setAutoPoll] = useState(true);
  const [stageFilter, setStageFilter] = useState('ALL_ACTIVE');
  const [minConfluence, setMinConfluence] = useState('ALL'); // 'ALL' | '2' | '3' | 'PINNED'
  const [engineFilter, setEngineFilter] = useState('ALL');
  const [councilSearch, setCouncilSearch] = useState('');
  const [visibleCount, setVisibleCount] = useState(80);
  const [expandedTicker, setExpandedTicker] = useState(null);
  const [actionToast, setActionToast] = useState('');
  const [noteDrafts, setNoteDrafts] = useState({});
  const [rulesDraft, setRulesDraft] = useState(null);
  const [savingRules, setSavingRules] = useState(false);

  // Interactive Ask-the-Council state
  const [chatHistory, setChatHistory] = useState([]);
  const [customQuestion, setCustomQuestion] = useState('');

  const quickTickers = ['SPY', 'QQQ', 'NVDA', 'TSLA', 'AAPL', 'MSFT', 'AMD', 'META', 'PLTR', 'SMCI'];

  const showToast = (msg) => {
    setActionToast(msg);
    setTimeout(() => setActionToast(''), 3500);
  };

  const fetchCouncilLedger = async () => {
    setCouncilLoading(true);
    try {
      const res = await fetch('/api/agent_council/ledger');
      if (res.ok) {
        const json = await res.json();
        setLedger(json);
        if (json.settings) setRulesDraft(json.settings);
      }
    } catch (err) {
      console.error('Council ledger fetch error:', err);
    } finally {
      setCouncilLoading(false);
    }
  };

  const triggerCouncilSweep = async (forceAlerts = false) => {
    setSweeping(true);
    try {
      const res = await fetch('/api/agent_council/sweep', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ force_alerts: forceAlerts }),
      });
      if (res.ok) {
        const json = await res.json();
        setLedger(json);
        if (json.settings) setRulesDraft(json.settings);
        showToast(`Sweep complete: ${json.stocks?.length || 0} stocks · ${json.stage_counts?.TRIGGERED || 0} triggered`);
      }
    } catch (err) {
      console.error('Sweep error:', err);
    } finally {
      setSweeping(false);
    }
  };

  const handleStockAction = async (targetTicker, action, note = '') => {
    try {
      const res = await fetch('/api/agent_council/stock_action', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ ticker: targetTicker, action, note }),
      });
      if (res.ok) {
        const json = await res.json();
        if (json.ledger) setLedger(json.ledger);
        if (action === 'dispatch_alert') {
          showToast(`Alert dispatched to Live Stream & Telegram for ${targetTicker}`);
        } else {
          showToast(`${targetTicker}: ${action} updated`);
        }
      }
    } catch (err) {
      console.error('Stock action error:', err);
    }
  };

  const handleSaveRules = async () => {
    if (!rulesDraft) return;
    setSavingRules(true);
    try {
      const res = await fetch('/api/agent_council/settings', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(rulesDraft),
      });
      if (res.ok) {
        const json = await res.json();
        setLedger((prev) => (prev ? { ...prev, settings: json.settings } : prev));
        showToast('Alert & Telegram rules saved');
      }
    } catch (err) {
      console.error('Save rules error:', err);
    } finally {
      setSavingRules(false);
    }
  };

  const handleAckAlerts = async (payload) => {
    try {
      const res = await fetch('/api/agent_council/alerts/ack', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      if (res.ok) {
        const json = await res.json();
        if (json.ledger) setLedger(json.ledger);
      }
    } catch (err) {
      console.error('Ack alert error:', err);
    }
  };

  useEffect(() => {
    fetchCouncilLedger();
  }, []);

  useEffect(() => {
    if (!autoPoll) return undefined;
    const id = setInterval(() => { fetchCouncilLedger(); }, 60000);
    return () => clearInterval(id);
  }, [autoPoll]);

  const fetchAgentsData = async (targetTicker) => {
    setLoading(true);
    setError(null);
    const clean = (targetTicker || 'NVDA').toUpperCase().trim();
    const urls = [
      `/api/agents?ticker=${encodeURIComponent(clean)}`,
      `http://127.0.0.1:5000/api/agents?ticker=${encodeURIComponent(clean)}`
    ];
    for (const url of urls) {
      try {
        const res = await fetch(url);
        if (!res.ok) continue;
        const json = await res.json();
        if (json && !json.error) {
          setData(json);
          const qaList = json.council_briefing?.qa_knowledge || [];
          setChatHistory(
            qaList.length > 0
              ? [{ role: 'assistant', title: `8-Agent Executive Briefing for ${clean}`, text: json.council_briefing?.executive_summary || json.synthesis }]
              : []
          );
          setLoading(false);
          return;
        }
      } catch (err) {
        // try fallback
      }
    }
    setError(`Failed to communicate with 8-Agent Autonomous Swarm for ${clean}.`);
    setLoading(false);
  };

  useEffect(() => {
    if (ticker) {
      fetchAgentsData(ticker);
    }
  }, [ticker]);

  const handleSearch = (e) => {
    e.preventDefault();
    if (!searchInput.trim()) return;
    const clean = searchInput.trim().toUpperCase();
    setTicker(clean);
    setSearchInput('');
  };

  const toggleTelemetry = (id) => {
    setExpandedTelemetry((prev) => ({
      ...prev,
      [id]: !prev[id]
    }));
  };

  const handleDispatchTelegram = async () => {
    if (!data) return;
    setDispatching(true);
    try {
      await fetch('/api/webhook_alert', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          ticker,
          source: 'agent_council',
          council: '🏛️ AGENT COUNCIL',
          message: data.synthesis || `8-Agent Council Alert for ${ticker}`,
          setup: data.synthesis || `8-Agent Council Alert for ${ticker}`,
          send_telegram: true,
          priority: 'HIGH'
        })
      });
      setDispatchSuccess(true);
      setTimeout(() => setDispatchSuccess(false), 3500);
    } catch (err) {
      console.error('Dispatch error:', err);
    } finally {
      setDispatching(false);
    }
  };

  const getAgentIcon = (id) => {
    switch (id) {
      case 'macro': return <Globe size={18} color="#38bdf8" />;
      case 'stage_canslim': return <Award size={18} color="#fbbf24" />;
      case 'technical': return <TrendingUp size={18} color="#10b981" />;
      case 'options_whale': return <Zap size={18} color="#00F0FF" />;
      case 'wyckoff_vsa': return <Layers size={18} color="#c084fc" />;
      case 'classical_geometry': return <Compass size={18} color="#f472b6" />;
      case 'fundamental': return <ShieldCheck size={18} color="#34d399" />;
      case 'sentiment': return <Activity size={18} color="#fb923c" />;
      default: return <Brain size={18} color="#00F0FF" />;
    }
  };

  const briefing = data?.council_briefing || {};
  const blueprint = data?.trade_blueprint || {};
  const agents = data?.agents || [];
  const confluence = data?.confluence_matrix || [];
  const unusualOptions = data?.unusual_options || [];
  const reddit = data?.reddit || [];
  const stocktwits = data?.stocktwits || [];
  const news = data?.x_updates || [];
  const surge = data?.surge_metrics || {};
  const scanner = data?.market_scanner || {};
  const voteTally = briefing.vote_tally || {
    bullish: agents.filter((a) => (a.stance || '').includes('BULLISH')).length,
    neutral: agents.filter((a) => a.stance === 'NEUTRAL').length,
    bearish: agents.filter((a) => (a.stance || '').includes('BEARISH')).length,
    total: agents.length || 8
  };

  // Dynamic Q&A Synthesizer using all 8 agents' live data
  const answerUserQuestion = (qText) => {
    const qLower = qText.toLowerCase();
    const qaPreset = (briefing.qa_knowledge || []).find((item) => item.q.toLowerCase() === qLower);
    if (qaPreset) {
      return qaPreset.a;
    }

    const kl = blueprint.key_levels || {};
    const optStrat = blueprint.options_strategy || {};
    const stageAg = agents.find((a) => a.id === 'stage_canslim') || {};
    const wyckAg = agents.find((a) => a.id === 'wyckoff_vsa') || {};
    const gannAg = agents.find((a) => a.id === 'classical_geometry') || {};
    const optAg = agents.find((a) => a.id === 'options_whale') || {};
    const macroAg = agents.find((a) => a.id === 'macro') || {};

    if (qLower.includes('gann') || qLower.includes('elliott') || qLower.includes('square') || qLower.includes('time')) {
      return `📐 **W.D. Gann & Elliott Wave Council (${gannAg.score || 68}%):** ${gannAg.headline || ''}\n• ${(gannAg.findings || []).join('\n• ')}`;
    }
    if (qLower.includes('wyckoff') || qLower.includes('stage') || qLower.includes('canslim') || qLower.includes('vcp')) {
      return `🏛️ **Weinstein Stage & Wyckoff Synthesis:**\n• **Stage/CANSLIM (${stageAg.score}%):** ${stageAg.headline}\n• **Wyckoff VSA (${wyckAg.score}%):** ${wyckAg.headline}\n• ${(stageAg.findings || []).slice(0, 2).join('\n• ')}`;
    }
    if (qLower.includes('option') || qLower.includes('gex') || qLower.includes('wall') || qLower.includes('call') || qLower.includes('put')) {
      return `🐋 **Options Whale & GEX Council (${optAg.score}%):** ${optAg.headline}\n• **Recommended Strategy:** ${optStrat.strategy_name || 'Vertical Spread'} — ${optStrat.structure || ''}\n• **Rationale:** ${optStrat.rationale || ''}\n• ${(optAg.findings || []).join('\n• ')}`;
    }
    if (qLower.includes('bottom') || qLower.includes('top') || qLower.includes('macro') || qLower.includes('sector')) {
      return `🧭 **Macro & 10-Year Sector Flow Council (${macroAg.score}%):** ${macroAg.headline}\n• ${(macroAg.findings || []).join('\n• ')}`;
    }
    if (qLower.includes('stop') || qLower.includes('entry') || qLower.includes('target') || qLower.includes('buy') || qLower.includes('trade')) {
      return `🎯 **Execution Blueprint for ${ticker} (Spot $${data?.spot_price?.toFixed(2)}):**\n• **Action:** ${blueprint.action} (${blueprint.suggested_sizing})\n• **Entry Zone:** $${blueprint.entry_zone_min} – $${blueprint.entry_zone_max} (AVWAP $${kl.avwap || '—'} / 10-EMA $${kl.ema10 || '—'})\n• **Invalidation Stop:** $${blueprint.stop_loss} (${blueprint.stop_loss_pct}%)\n• **Targets:** Target 1 $${blueprint.target_1} (+${blueprint.target_1_pct}%) · Target 2 $${blueprint.target_2} (+${blueprint.target_2_pct}%) · R/R ${blueprint.risk_reward_ratio}`;
    }

    return (
      `🧠 **8-Council Omni-Quant Synthesis for ${ticker} (Conviction: ${briefing.master_conviction_score}% — ${briefing.verdict_title}):**\n` +
      `• **Action Directive:** ${blueprint.action} | Entry: $${blueprint.entry_zone_min}–$${blueprint.entry_zone_max} | Stop: $${blueprint.stop_loss} | T1: $${blueprint.target_1} | T2: $${blueprint.target_2}\n` +
      `• **Stage & Wyckoff:** ${stageAg.headline} | ${wyckAg.headline}\n` +
      `• **Options & Gann:** ${optAg.headline} | ${gannAg.headline}\n` +
      `• **Chief Skeptic Risk:** ${briefing.chief_skeptic}`
    );
  };

  const handleAskQuestion = (qStr) => {
    const cleanQ = (qStr || customQuestion).trim();
    if (!cleanQ) return;
    const reply = answerUserQuestion(cleanQ);
    setChatHistory((prev) => [
      ...prev,
      { role: 'user', text: cleanQ },
      { role: 'assistant', title: `8-Council Response · ${ticker}`, text: reply }
    ]);
    setCustomQuestion('');
  };

  // 8-Axis Octagonal Radar Chart
  const renderConfluenceRadar = () => {
    const radarData = data?.radar_data && data.radar_data.length >= 5 ? data.radar_data : [
      { axis: 'Stage/CANSLIM', score: 75, weight: '20%' },
      { axis: 'Whale & GEX', score: 74, weight: '18%' },
      { axis: 'Tech/Squeeze', score: 65, weight: '15%' },
      { axis: 'Macro/SecFlow', score: 55, weight: '15%' },
      { axis: 'Wyckoff VSA', score: 62, weight: '12%' },
      { axis: 'Gann/Elliott', score: 68, weight: '10%' },
      { axis: 'Fundamentals', score: 80, weight: '5%' },
      { axis: 'Sentiment/NLP', score: 65, weight: '5%' }
    ];

    const cx = 195;
    const cy = 148;
    const R = 95;
    const numAxes = radarData.length;

    const getPolygonPoints = (radiusRatio) =>
      radarData.map((_, i) => {
        const angle = -Math.PI / 2 + (i * 2 * Math.PI) / numAxes;
        const x = cx + R * radiusRatio * Math.cos(angle);
        const y = cy + R * radiusRatio * Math.sin(angle);
        return `${x.toFixed(1)},${y.toFixed(1)}`;
      }).join(' ');

    const dataPoints = radarData.map((d, i) => {
      const ratio = Math.max(Math.min((d.score || 50) / 100, 1), 0.12);
      const angle = -Math.PI / 2 + (i * 2 * Math.PI) / numAxes;
      const x = cx + R * ratio * Math.cos(angle);
      const y = cy + R * ratio * Math.sin(angle);
      return { x, y, score: d.score, axis: d.axis, weight: d.weight };
    });

    const dataPolygonString = dataPoints.map((p) => `${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(' ');

    return (
      <div className="agents-radar-container">
        <div className="agents-radar-header">
          <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
            <Layers size={14} color="#00F0FF" />
            <span className="agents-radar-title">{numAxes}-Council Omni-Quant Confluence Geometry Radar</span>
          </div>
          <span className="agents-radar-badge">Multi-Engine Octagonal Synthesis</span>
        </div>

        <div className="agents-radar-content-row">
          <div className="agents-radar-svg-wrap">
            <svg viewBox="0 0 390 296" className="agents-radar-svg">
              <defs>
                <linearGradient id="polyGradient8" x1="0%" y1="0%" x2="100%" y2="100%">
                  <stop offset="0%" stopColor="#00F0FF" stopOpacity="0.42" />
                  <stop offset="50%" stopColor="#a855f7" stopOpacity="0.28" />
                  <stop offset="100%" stopColor="#10b981" stopOpacity="0.38" />
                </linearGradient>
              </defs>

              {[0.25, 0.5, 0.75, 1.0].map((ring, idx) => (
                <polygon
                  key={idx}
                  points={getPolygonPoints(ring)}
                  fill={idx === 3 ? 'rgba(15, 23, 42, 0.45)' : 'none'}
                  stroke="rgba(255, 255, 255, 0.09)"
                  strokeWidth={idx === 3 ? '1.5' : '1'}
                  strokeDasharray={idx === 3 ? 'none' : '3,3'}
                />
              ))}

              {radarData.map((_, i) => {
                const angle = -Math.PI / 2 + (i * 2 * Math.PI) / numAxes;
                const x = cx + R * Math.cos(angle);
                const y = cy + R * Math.sin(angle);
                return <line key={i} x1={cx} y1={cy} x2={x} y2={y} stroke="rgba(255, 255, 255, 0.15)" strokeWidth="1" />;
              })}

              <polygon
                points={dataPolygonString}
                fill="url(#polyGradient8)"
                stroke="#00F0FF"
                strokeWidth="2.4"
                style={{ filter: 'drop-shadow(0 0 8px rgba(0, 240, 255, 0.4))' }}
              />

              {dataPoints.map((p, i) => {
                const angle = -Math.PI / 2 + (i * 2 * Math.PI) / numAxes;
                const labelDist = R + 24;
                const lx = cx + labelDist * Math.cos(angle);
                const ly = cy + labelDist * Math.sin(angle) + 3;
                return (
                  <g key={i}>
                    <circle cx={p.x} cy={p.y} r="4.5" fill={p.score >= 70 ? '#00E676' : p.score >= 50 ? '#fbbf24' : '#f43f5e'} stroke="#060910" strokeWidth="2" />
                    <text x={lx} y={ly} textAnchor="middle" fill="#e2e8f0" fontSize="9.5" fontFamily="monospace" fontWeight="700">
                      {p.axis} ({p.score}%)
                    </text>
                  </g>
                );
              })}
            </svg>
          </div>

          <div className="agents-radar-legend-col">
            <div className="agents-radar-stat-box">
              <span className="agents-radar-stat-lbl">8-Council Consensus</span>
              <span className="agents-radar-stat-val cyan">
                {briefing.master_conviction_score || 70}%
              </span>
              <span className="agents-radar-stat-sub">
                {voteTally.bullish} Bull · {voteTally.neutral} Neut · {voteTally.bearish} Bear
              </span>
            </div>

            <div className="agents-radar-axes-list">
              {radarData.map((d, i) => (
                <div key={i} className="agents-radar-axis-row">
                  <span className="agents-radar-axis-name">{d.axis}</span>
                  <div className="agents-radar-mini-bar">
                    <div
                      className="agents-radar-mini-fill"
                      style={{
                        width: `${d.score}%`,
                        background: d.score >= 70 ? '#10b981' : d.score >= 50 ? '#38bdf8' : '#f43f5e'
                      }}
                    />
                  </div>
                  <span className="agents-radar-axis-score">{d.score}%</span>
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>
    );
  };

  const councilStocks = useMemo(() => (Array.isArray(ledger?.stocks) ? ledger.stocks : []), [ledger]);
  const councilAlerts = useMemo(() => (Array.isArray(ledger?.alerts) ? ledger.alerts : []), [ledger]);
  const stageCounts = ledger?.stage_counts || {};
  const macroCtx = ledger?.macro_context || {};
  const scorecard = ledger?.scorecard || {};
  const scannerStats = Array.isArray(ledger?.scanners) ? ledger.scanners : [];

  const filteredCouncilStocks = useMemo(() => {
    const q = councilSearch.trim().toUpperCase();
    return councilStocks.filter((st) => {
      if (stageFilter === 'ALL_ACTIVE' && (st.lifecycle_state === 'ARCHIVED' || st.lifecycle_state === 'STOPPED')) return false;
      else if (stageFilter === 'STOPPED_ARCHIVED' && st.lifecycle_state !== 'ARCHIVED' && st.lifecycle_state !== 'STOPPED') return false;
      else if (stageFilter !== 'ALL_ACTIVE' && stageFilter !== 'STOPPED_ARCHIVED' && st.lifecycle_state !== stageFilter) return false;

      if (minConfluence === '2' && st.engine_count < 2) return false;
      if (minConfluence === '3' && st.engine_count < 3) return false;
      if (minConfluence === 'PINNED' && !st.pinned) return false;

      if (engineFilter !== 'ALL' && !(st.engines || []).includes(engineFilter)) return false;

      if (q) {
        const hay = `${st.ticker} ${st.company_name} ${st.sector}`.toUpperCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  }, [councilStocks, stageFilter, minConfluence, engineFilter, councilSearch]);

  useEffect(() => {
    setVisibleCount(80);
  }, [stageFilter, minConfluence, engineFilter, councilSearch]);

  const topMultiPick = useMemo(
    () => councilStocks.find((s) => s.lifecycle_state === 'TRIGGERED' || s.engine_count >= 3) || councilStocks[0],
    [councilStocks],
  );

  const openDeepDive = (tk) => {
    if (!tk) return;
    setTicker(tk.toUpperCase());
    setWorkspaceMode('deep_dive');
  };

  return (
    <div className="agents-terminal-root">
      {/* ================================================================== */}
      {/* 0. TOP COUNCIL WORKSPACE NAVIGATION BAR                            */}
      {/* ================================================================== */}
      <div className="council-workspace" style={{ marginBottom: 16 }}>
        <div className="council-mode-bar">
          <div className="council-mode-tabs">
            <button
              type="button"
              onClick={() => setWorkspaceMode('council_tracker')}
              className={`council-mode-btn ${workspaceMode === 'council_tracker' ? 'active' : ''}`}
            >
              🏛️ Council Tracker ({stageCounts.TOTAL ?? councilStocks.length})
            </button>
            <button
              type="button"
              onClick={() => setWorkspaceMode('alerts_rules')}
              className={`council-mode-btn ${workspaceMode === 'alerts_rules' ? 'active' : ''}`}
            >
              <Bell size={13} />
              Alerts &amp; Rules
              {(ledger?.unread_alerts ?? 0) > 0 && (
                <span className="council-unread-badge">{ledger.unread_alerts}</span>
              )}
            </button>
            <button
              type="button"
              onClick={() => setWorkspaceMode('scorecard')}
              className={`council-mode-btn ${workspaceMode === 'scorecard' ? 'active' : ''}`}
            >
              <Award size={13} /> Agent Scorecard
            </button>
            <button
              type="button"
              onClick={() => setWorkspaceMode('deep_dive')}
              className={`council-mode-btn ${workspaceMode === 'deep_dive' ? 'active' : ''}`}
            >
              <Brain size={13} /> 8-Council Deep Dive ({ticker})
            </button>
          </div>

          <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
            {actionToast && (
              <span style={{ fontSize: 10.5, fontFamily: 'JetBrains Mono, monospace', color: '#00E676', background: 'rgba(0,230,118,0.12)', border: '1px solid rgba(0,230,118,0.35)', padding: '3px 9px', borderRadius: 6 }}>
                {actionToast}
              </span>
            )}
            <button
              type="button"
              onClick={() => triggerCouncilSweep(false)}
              disabled={sweeping}
              className="council-mode-btn"
              style={{ borderColor: 'rgba(0,230,118,0.4)', color: '#00E676' }}
            >
              <RefreshCw size={12} className={sweeping ? 'animate-pulse' : ''} />
              {sweeping ? 'Sweeping...' : 'Sweep All Scanners'}
            </button>
            <button
              type="button"
              onClick={() => setAutoPoll((v) => !v)}
              className={`council-mode-btn ${autoPoll ? 'active' : ''}`}
            >
              Auto 60s {autoPoll ? 'ON' : 'OFF'}
            </button>
          </div>
        </div>

        {/* ================================================================ */}
        {/* WORKSPACE VIEW A: PERSISTENT MULTI-SCANNER COUNCIL TRACKER       */}
        {/* ================================================================ */}
        {workspaceMode === 'council_tracker' && (
          <>
            <div className="council-kpi-strip">
              <div className="council-kpi-card" style={{ borderTop: '2px solid #00F0FF' }}>
                <span className="council-kpi-lbl">Tracked Active</span>
                <span className="council-kpi-val" style={{ color: '#00F0FF' }}>{stageCounts.TOTAL ?? 0}</span>
              </div>
              <div className="council-kpi-card" style={{ borderTop: '2px solid #fbbf24' }}>
                <span className="council-kpi-lbl">2+ Engine Conf.</span>
                <span className="council-kpi-val" style={{ color: '#fbbf24' }}>{stageCounts.MULTI_ENGINE ?? 0}</span>
              </div>
              <div className="council-kpi-card" style={{ borderTop: '2px solid #00E676' }}>
                <span className="council-kpi-lbl">Triggered Now</span>
                <span className="council-kpi-val" style={{ color: '#00E676' }}>{stageCounts.TRIGGERED ?? 0}</span>
              </div>
              <div className="council-kpi-card">
                <span className="council-kpi-lbl">Stalking Pivot</span>
                <span className="council-kpi-val" style={{ color: '#38bdf8' }}>{stageCounts.STALKING ?? 0}</span>
              </div>
              <div className="council-kpi-card">
                <span className="council-kpi-lbl">Risk Alerts</span>
                <span className="council-kpi-val" style={{ color: '#ff5c85' }}>{stageCounts.RISK_ALERT ?? 0}</span>
              </div>
              <div className="council-kpi-card">
                <span className="council-kpi-lbl">Engines Synced</span>
                <span className="council-kpi-val">{scannerStats.length}</span>
              </div>
              <div className="council-kpi-card">
                <span className="council-kpi-lbl">Alerts Dispatched</span>
                <span className="council-kpi-val" style={{ color: '#c084fc' }}>{councilAlerts.length}</span>
              </div>
            </div>

            <div className="council-brief-bar">
              <div>
                <strong style={{ color: '#00F0FF' }}>MACRO GATEKEEPER: </strong>
                {macroCtx.quadrant || 'DEFLATION'} · Health {Number(macroCtx.health_score ?? 50).toFixed(1)}/100 · HYG {Number(macroCtx.hyg_z ?? 0).toFixed(2)}σ · VIX {Number(macroCtx.vix ?? 18).toFixed(1)}
                {topMultiPick && (
                  <span style={{ marginLeft: 12 }}>
                    <strong style={{ color: '#00E676' }}>TOP COUNCIL PICK: </strong>
                    <button type="button" onClick={() => openDeepDive(topMultiPick.ticker)} className="council-mini-btn alert" style={{ marginLeft: 4 }}>
                      {topMultiPick.ticker} ({topMultiPick.council_score}/100 · {topMultiPick.engine_count} engines)
                    </button>
                  </span>
                )}
              </div>
              <div style={{ fontSize: 10, color: '#94a3b8', fontFamily: 'JetBrains Mono, monospace', display: 'flex', flexWrap: 'wrap', gap: 10, alignItems: 'center' }}>
                <span style={{ color: '#00E676', fontWeight: 800 }}>
                  TRACKING: ≥{ledger?.settings?.min_tracking_days ?? 28}d (4W){ledger?.settings?.keep_until_thesis_breaks !== false ? ' or Until Thesis Breaks' : ' Min'}
                </span>
                <span style={{ color: '#64748b' }}>
                  Last sweep: {ledger?.last_sweep_at ? String(ledger.last_sweep_at).slice(11, 19) : '—'} ({ledger?.last_sweep_duration_ms ?? 0}ms)
                </span>
              </div>
            </div>

            <div className="council-filter-bar">
              <div className="council-stage-pills">
                {[
                  { id: 'ALL_ACTIVE', label: `All Active (${stageCounts.TOTAL ?? 0})` },
                  { id: 'TRIGGERED', label: `🔥 Triggered (${stageCounts.TRIGGERED ?? 0})` },
                  { id: 'STALKING', label: `🎯 Stalking (${stageCounts.STALKING ?? 0})` },
                  { id: 'ACTIVE', label: `📈 Trailing (${stageCounts.ACTIVE ?? 0})` },
                  { id: 'RISK_ALERT', label: `⚠️ Risk Alerts (${stageCounts.RISK_ALERT ?? 0})` },
                  { id: 'TARGET_HIT', label: `✅ Target Hit (${stageCounts.TARGET_HIT ?? 0})` },
                  { id: 'STOPPED_ARCHIVED', label: `🛑 Thesis Broken / Arch (${(stageCounts.STOPPED ?? 0) + (stageCounts.ARCHIVED ?? 0)})` },
                ].map((f) => (
                  <button
                    key={f.id}
                    type="button"
                    onClick={() => setStageFilter(f.id)}
                    className={`council-stage-pill ${stageFilter === f.id ? 'active' : ''}`}
                  >
                    {f.label}
                  </button>
                ))}
              </div>

              <div className="council-filter-controls">
                <input
                  type="text"
                  placeholder="Filter ticker..."
                  value={councilSearch}
                  onChange={(e) => setCouncilSearch(e.target.value)}
                  className="council-input"
                  style={{ width: 122 }}
                />
                <select value={minConfluence} onChange={(e) => setMinConfluence(e.target.value)} className="council-select">
                  <option value="ALL">All Engines</option>
                  <option value="2">2+ Engines</option>
                  <option value="3">3+ Engines</option>
                  <option value="PINNED">Pinned Only</option>
                </select>
                <select value={engineFilter} onChange={(e) => setEngineFilter(e.target.value)} className="council-select">
                  <option value="ALL">Every Scanner ({scannerStats.length})</option>
                  {scannerStats.map((s) => (
                    <option key={s.engine} value={s.engine}>{s.engine} ({s.signals})</option>
                  ))}
                </select>
              </div>
            </div>

            <div className="council-table-wrap">
              {councilLoading && councilStocks.length === 0 ? (
                <div style={{ padding: 30, textAlign: 'center', color: '#00F0FF', fontFamily: 'JetBrains Mono, monospace', fontSize: 12 }}>
                  Sweeping all 19 scanner engines into the Council Ledger...
                </div>
              ) : (
                <table className="council-table">
                  <thead>
                    <tr>
                      <th>Ticker · State</th>
                      <th>Scanners</th>
                      <th>Score · 6 Votes</th>
                      <th>Spot · 1D</th>
                      <th>Pivot · Stop · T1</th>
                      <th>Actions</th>
                    </tr>
                  </thead>
                  <tbody>
                    {filteredCouncilStocks.slice(0, visibleCount).map((st) => {
                      const isExp = expandedTicker === st.ticker;
                      const votes = st.agent_votes || [];
                      return (
                        <React.Fragment key={st.ticker}>
                          <tr>
                            <td>
                              <div style={{ display: 'flex', alignItems: 'center', gap: 5 }}>
                                <strong style={{ color: '#ffffff', fontSize: 12 }}>{st.ticker}</strong>
                                {st.pinned && <Pin size={10} color="#fbbf24" />}
                                <span className={`council-state-pill ${st.lifecycle_state}`}>
                                  {st.lifecycle_state}
                                </span>
                              </div>
                              <div style={{ fontSize: 9, color: '#64748b', marginTop: 2, display: 'flex', flexWrap: 'wrap', gap: 4, alignItems: 'center' }}>
                                <span>{st.sector}</span>
                                <span>·</span>
                                <span style={{ color: '#cbd5e1' }}>
                                  Day {st.days_tracked}/{st.min_tracking_days || 28}d
                                </span>
                                <span
                                  style={{
                                    fontWeight: 800,
                                    color: st.thesis_status === 'BROKEN' ? '#ff5c85' : st.thesis_status === 'WATCH' ? '#fbbf24' : '#00E676',
                                  }}
                                  title={st.thesis_reason || ''}
                                >
                                  · {st.thesis_status || 'INTACT'}
                                </span>
                              </div>
                            </td>
                            <td>
                              <div className="council-eng-chips">
                                {(st.engines || []).slice(0, 2).map((eng) => (
                                  <span key={eng} className="council-eng-chip">{eng}</span>
                                ))}
                                {(st.engines || []).length > 2 && (
                                  <span className="council-eng-chip">+{st.engines.length - 2} ({st.engine_count})</span>
                                )}
                              </div>
                            </td>
                            <td>
                              <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                                <strong style={{ color: st.council_score >= 70 ? '#00E676' : st.council_score >= 55 ? '#38bdf8' : '#ff5c85' }}>
                                  {st.council_score}
                                </strong>
                                <div className="council-vote-dots" title={votes.map((v) => `${v.name}: ${v.vote} (${v.score}%)`).join('\n')}>
                                  {votes.map((v) => {
                                    const col = (v.vote === 'BULLISH' || v.vote === 'CLEAR')
                                      ? '#00E676'
                                      : (v.vote === 'BEARISH' || v.vote === 'VETO')
                                        ? '#ff3366'
                                        : '#fbbf24';
                                    return <span key={v.id} className="council-vote-dot" style={{ background: col }} />;
                                  })}
                                </div>
                              </div>
                              <div style={{ fontSize: 8.8, color: '#94a3b8', marginTop: 2 }}>{st.council_verdict}</div>
                            </td>
                            <td>
                              <div style={{ fontWeight: 800, color: '#f8fafc' }}>${Number(st.spot_price).toFixed(2)}</div>
                              <div style={{ fontSize: 9, color: st.change_1d_pct >= 0 ? '#00E676' : '#ff5c85' }}>
                                {st.change_1d_pct >= 0 ? `+${st.change_1d_pct}%` : `${st.change_1d_pct}%`}
                              </div>
                            </td>
                            <td>
                              <div style={{ fontSize: 9.5, color: '#cbd5e1', whiteSpace: 'nowrap' }}>
                                P ${Number(st.entry_pivot).toFixed(2)} ({st.dist_to_pivot_pct >= 0 ? `+${st.dist_to_pivot_pct}%` : `${st.dist_to_pivot_pct}%`})
                              </div>
                              <div style={{ fontSize: 9, color: '#94a3b8', whiteSpace: 'nowrap' }}>
                                S <span style={{ color: '#ff5c85' }}>${Number(st.stop_loss).toFixed(2)}</span> · T1 <span style={{ color: '#00E676' }}>${Number(st.target_1).toFixed(2)}</span>
                              </div>
                            </td>
                            <td>
                              <div className="council-action-btns">
                                <button
                                  type="button"
                                  onClick={() => setExpandedTicker(isExp ? null : st.ticker)}
                                  className="council-mini-btn"
                                >
                                  {isExp ? 'Hide' : 'Debate'}
                                </button>
                                <button
                                  type="button"
                                  onClick={() => openDeepDive(st.ticker)}
                                  className="council-mini-btn"
                                >
                                  Deep Dive
                                </button>
                                <button
                                  type="button"
                                  onClick={() => handleStockAction(st.ticker, st.pinned ? 'unpin' : 'pin')}
                                  className={`council-mini-btn ${st.pinned ? 'pinned' : ''}`}
                                  title="Pin / Watchlist"
                                >
                                  Pin
                                </button>
                                <button
                                  type="button"
                                  onClick={() => handleStockAction(st.ticker, 'dispatch_alert')}
                                  className="council-mini-btn alert"
                                  title="Send Live SSE & Telegram Alert"
                                >
                                  Alert
                                </button>
                                <button
                                  type="button"
                                  onClick={() => handleStockAction(st.ticker, st.lifecycle_state === 'ARCHIVED' ? 'restore' : 'archive')}
                                  className="council-mini-btn"
                                >
                                  {st.lifecycle_state === 'ARCHIVED' ? 'Rest' : 'Arch'}
                                </button>
                              </div>
                            </td>
                          </tr>

                          {isExp && (
                            <tr>
                              <td colSpan={6} style={{ padding: 0 }}>
                                <div className="council-debate-drawer">
                                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 8 }}>
                                    <div style={{ display: 'flex', flexDirection: 'column', gap: 2 }}>
                                      <strong style={{ color: '#00F0FF', fontSize: 11.5 }}>
                                        6-AGENT COUNCIL DEBATE · {st.ticker} ({st.company_name}) · Day {st.days_tracked}/{st.min_tracking_days || 28}d · RVOL {st.rvol}x · RSI {st.rsi14}
                                      </strong>
                                      <div style={{ fontSize: 10, color: st.thesis_status === 'BROKEN' ? '#ff5c85' : st.thesis_status === 'WATCH' ? '#fbbf24' : '#00E676', fontWeight: 700 }}>
                                        Thesis {st.thesis_status || 'INTACT'}: {st.thesis_reason || 'Holding structural support'}
                                      </div>
                                    </div>
                                    <div style={{ display: 'flex', gap: 6, alignItems: 'center' }}>
                                      <input
                                        type="text"
                                        placeholder="Add note..."
                                        value={noteDrafts[st.ticker] ?? st.notes ?? ''}
                                        onChange={(e) => setNoteDrafts((prev) => ({ ...prev, [st.ticker]: e.target.value }))}
                                        className="council-input"
                                      />
                                      <button
                                        type="button"
                                        onClick={() => handleStockAction(st.ticker, 'note', noteDrafts[st.ticker] ?? '')}
                                        className="council-mini-btn"
                                      >
                                        Save Note
                                      </button>
                                    </div>
                                  </div>

                                  <div className="council-debate-grid">
                                    {votes.map((v) => {
                                      const vCol = (v.vote === 'BULLISH' || v.vote === 'CLEAR')
                                        ? '#00E676'
                                        : (v.vote === 'BEARISH' || v.vote === 'VETO')
                                          ? '#ff5c85'
                                          : '#fbbf24';
                                      return (
                                        <div key={v.id} className="council-agent-box" style={{ borderTop: `2px solid ${vCol}` }}>
                                          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', fontSize: 10.5 }}>
                                            <strong style={{ color: '#f8fafc' }}>{v.name}</strong>
                                            <span style={{ color: vCol, fontWeight: 900 }}>{v.vote} ({v.score})</span>
                                          </div>
                                          <div style={{ fontSize: 10, color: '#94a3b8', lineHeight: 1.4 }}>{v.reason}</div>
                                        </div>
                                      );
                                    })}
                                  </div>

                                  {(st.transitions || []).length > 0 && (
                                    <div style={{ fontSize: 10, color: '#94a3b8' }}>
                                      <strong style={{ color: '#cbd5e1' }}>Recent State Transitions: </strong>
                                      {st.transitions.slice(0, 4).map((tr, i) => (
                                        <span key={i} style={{ marginRight: 10 }}>
                                          {String(tr.created_at).slice(5, 16).replace('T', ' ')}: {tr.from_state} → {tr.to_state} (${tr.price})
                                        </span>
                                      ))}
                                    </div>
                                  )}
                                </div>
                              </td>
                            </tr>
                          )}
                        </React.Fragment>
                      );
                    })}
                  </tbody>
                </table>
              )}
            </div>

            {filteredCouncilStocks.length > 0 && (
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 8, padding: '4px 6px', fontSize: 10.5, color: '#94a3b8', fontFamily: 'JetBrains Mono, monospace' }}>
                <span>
                  Showing <strong style={{ color: '#f8fafc' }}>{Math.min(visibleCount, filteredCouncilStocks.length)}</strong> of{' '}
                  <strong style={{ color: '#00F0FF' }}>{filteredCouncilStocks.length}</strong> matching tracked stocks
                </span>
                {filteredCouncilStocks.length > visibleCount && (
                  <div style={{ display: 'flex', gap: 6 }}>
                    <button type="button" onClick={() => setVisibleCount((c) => c + 80)} className="council-mini-btn">
                      Show +80 More
                    </button>
                    <button type="button" onClick={() => setVisibleCount(filteredCouncilStocks.length)} className="council-mini-btn alert">
                      Show All ({filteredCouncilStocks.length})
                    </button>
                  </div>
                )}
              </div>
            )}
          </>
        )}

        {/* ================================================================ */}
        {/* WORKSPACE VIEW B: COUNCIL ALERTS CONSOLE & TELEMETRY RULES       */}
        {/* ================================================================ */}
        {workspaceMode === 'alerts_rules' && (
          <div className="council-alerts-layout">
            <div className="council-panel-card">
              <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
                <strong style={{ fontSize: 12, color: '#00F0FF', fontFamily: 'JetBrains Mono, monospace', display: 'inline-flex', alignItems: 'center', gap: 6 }}>
                  <SlidersHorizontal size={14} /> ALERT &amp; TELEGRAM RULES
                </strong>
                <button type="button" onClick={() => triggerCouncilSweep(true)} disabled={sweeping} className="council-mini-btn alert">
                  {sweeping ? 'Testing...' : 'Test Alert Sweep'}
                </button>
              </div>

              {rulesDraft && (
                <>
                  {[
                    { key: 'auto_alerts_enabled', label: 'Autonomous Background Alerts' },
                    { key: 'telegram_enabled', label: 'Dispatch High-Signal Telegram' },
                    { key: 'alert_on_triggered', label: 'Alert on Breakout Triggered' },
                    { key: 'alert_on_high_confluence', label: 'Alert on High Multi-Engine Confluence' },
                    { key: 'alert_on_target_hit', label: 'Alert on Target 1 Reached' },
                    { key: 'alert_on_stop_hit', label: 'Alert on Stop Loss Breach' },
                    { key: 'alert_on_thesis_break', label: 'Alert on Thesis Break (Stop / 50-200SMA / -12% DD)' },
                    { key: 'alert_on_risk_veto', label: "Alert on Devil's Advocate Risk Veto" },
                    { key: 'keep_until_thesis_breaks', label: 'Keep Tracking Past 4W Until Thesis Breaks' },
                  ].map((opt) => (
                    <label key={opt.key} className="council-setting-row" style={{ cursor: 'pointer' }}>
                      <span>{opt.label}</span>
                      <input
                        type="checkbox"
                        checked={Boolean(rulesDraft[opt.key])}
                        onChange={(e) => setRulesDraft((prev) => ({ ...prev, [opt.key]: e.target.checked }))}
                      />
                    </label>
                  ))}

                  <div className="council-setting-row">
                    <span>Minimum Tracking Floor</span>
                    <select
                      value={rulesDraft.min_tracking_days ?? 28}
                      onChange={(e) => setRulesDraft((prev) => ({ ...prev, min_tracking_days: Number(e.target.value) }))}
                      className="council-select"
                    >
                      <option value={28}>28 Days (4 Weeks)</option>
                      <option value={42}>42 Days (6 Weeks)</option>
                      <option value={60}>60 Days (2 Months)</option>
                      <option value={90}>90 Days (1 Quarter)</option>
                    </select>
                  </div>

                  <div className="council-setting-row">
                    <span>Min Engine Confluence</span>
                    <select
                      value={rulesDraft.min_alert_confluence}
                      onChange={(e) => setRulesDraft((prev) => ({ ...prev, min_alert_confluence: Number(e.target.value) }))}
                      className="council-select"
                    >
                      {[1, 2, 3, 4].map((n) => <option key={n} value={n}>{n}+ Engines</option>)}
                    </select>
                  </div>

                  <div className="council-setting-row">
                    <span>Min Council Score ({rulesDraft.min_alert_score})</span>
                    <input
                      type="range"
                      min={55}
                      max={85}
                      step={5}
                      value={rulesDraft.min_alert_score}
                      onChange={(e) => setRulesDraft((prev) => ({ ...prev, min_alert_score: Number(e.target.value) }))}
                    />
                  </div>

                  <div className="council-setting-row">
                    <span>Per-Ticker Cooldown</span>
                    <select
                      value={rulesDraft.cooldown_minutes}
                      onChange={(e) => setRulesDraft((prev) => ({ ...prev, cooldown_minutes: Number(e.target.value) }))}
                      className="council-select"
                    >
                      <option value={30}>30 min</option>
                      <option value={60}>1 hour</option>
                      <option value={120}>2 hours</option>
                      <option value={240}>4 hours</option>
                    </select>
                  </div>

                  <button
                    type="button"
                    onClick={handleSaveRules}
                    disabled={savingRules}
                    className="agents-search-btn"
                    style={{ justifyContent: 'center', marginTop: 4 }}
                  >
                    <CheckCircle2 size={14} /> {savingRules ? 'Saving...' : 'Save Alert & Telegram Rules'}
                  </button>
                </>
              )}
            </div>

            <div className="council-panel-card">
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 8 }}>
                <strong style={{ fontSize: 12, color: '#f8fafc', fontFamily: 'JetBrains Mono, monospace', display: 'inline-flex', alignItems: 'center', gap: 6 }}>
                  <Bell size={14} color="#00F0FF" /> CHRONOLOGICAL AGENT COUNCIL ALERTS ({councilAlerts.length})
                </strong>
                <button type="button" onClick={() => handleAckAlerts({ all: true })} className="council-mini-btn">
                  Acknowledge All ({ledger?.unread_alerts ?? 0})
                </button>
              </div>

              <div style={{ display: 'flex', flexDirection: 'column', gap: 8, maxHeight: 540, overflowY: 'auto' }}>
                {councilAlerts.length === 0 ? (
                  <div style={{ color: '#64748b', padding: 24, textAlign: 'center', fontFamily: 'JetBrains Mono, monospace', fontSize: 11 }}>
                    No council alerts recorded yet. Click "Test Alert Sweep" or click "Alert" on any tracked stock.
                  </div>
                ) : (
                  councilAlerts.map((al) => (
                    <div key={al.id} className={`council-alert-row ${!al.acknowledged ? 'unread' : ''}`}>
                      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 6 }}>
                        <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                          <span className={`council-state-pill ${al.state_to}`}>{al.alert_type}</span>
                          <strong style={{ color: '#ffffff', fontSize: 12 }}>{al.ticker}</strong>
                          <span style={{ fontSize: 10, color: '#94a3b8' }}>
                            Score {al.council_score}/100 · {al.engine_count} engines
                          </span>
                        </div>
                        <div style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: 9.5, color: '#64748b', fontFamily: 'JetBrains Mono, monospace' }}>
                          {al.sent_sse && <span style={{ color: '#00F0FF' }}>SSE ✓</span>}
                          {al.sent_telegram && <span style={{ color: '#00E676' }}>TG ✓</span>}
                          <span>{String(al.created_at).slice(5, 16).replace('T', ' ')}</span>
                          {!al.acknowledged && (
                            <button type="button" onClick={() => handleAckAlerts({ id: al.id })} className="council-mini-btn">
                              Ack
                            </button>
                          )}
                          <button type="button" onClick={() => openDeepDive(al.ticker)} className="council-mini-btn">
                            Inspect
                          </button>
                        </div>
                      </div>
                      <div style={{ fontSize: 11, color: '#cbd5e1', lineHeight: 1.45 }}>{al.message}</div>
                    </div>
                  ))
                )}
              </div>
            </div>
          </div>
        )}

        {/* ================================================================ */}
        {/* WORKSPACE VIEW C: SELF-CORRECTING AGENT & SCANNER SCORECARD      */}
        {/* ================================================================ */}
        {workspaceMode === 'scorecard' && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
            <div className="council-panel-card">
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 8 }}>
                <strong style={{ fontSize: 12.5, color: '#00F0FF', fontFamily: 'JetBrains Mono, monospace' }}>
                  🏆 6-AGENT SELF-CORRECTING ACCURACY &amp; WEIGHT CALIBRATION (10D TRAILING LAKEHOUSE OUTCOMES)
                </strong>
                <span style={{ fontSize: 10.5, color: '#94a3b8', fontFamily: 'JetBrains Mono, monospace' }}>
                  Universe n={scorecard.universe_sample_n ?? 0} · Multi-Engine WR: {scorecard.multi_engine_10d?.win_rate_pct ?? '—'}% ({scorecard.multi_engine_10d?.avg_ret_pct ?? '—'}%)
                </span>
              </div>

              <div className="council-scorecard-grid">
                {(scorecard.agents || []).map((ag) => (
                  <div key={ag.id} className="council-agent-box" style={{ borderTop: '2px solid #00F0FF' }}>
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                      <strong style={{ color: '#f8fafc', fontSize: 11.5 }}>{ag.name}</strong>
                      <span style={{ fontSize: 10, color: '#fbbf24', fontWeight: 800 }}>Wt {ag.weight_pct}%</span>
                    </div>
                    <div style={{ fontSize: 10, color: '#94a3b8' }}>{ag.role}</div>
                    <div style={{ display: 'flex', justifyContent: 'space-between', marginTop: 4, fontSize: 10.5, fontFamily: 'JetBrains Mono, monospace' }}>
                      <span style={{ color: '#00E676', fontWeight: 800 }}>Win Rate: {ag.win_rate_pct != null ? `${ag.win_rate_pct}%` : '—'}</span>
                      <span style={{ color: '#38bdf8' }}>Avg 10D: {ag.avg_10d_ret_pct != null ? `${ag.avg_10d_ret_pct >= 0 ? '+' : ''}${ag.avg_10d_ret_pct}%` : '—'}</span>
                      <span style={{ color: '#64748b' }}>n={ag.sample_n}</span>
                    </div>
                  </div>
                ))}
              </div>
            </div>

            <div className="council-table-wrap">
              <table className="council-table">
                <thead>
                  <tr>
                    <th>Scanner / Engine</th>
                    <th>Tracked Stocks</th>
                    <th>Weight Mult</th>
                    <th>10D Win Rate</th>
                    <th>Avg 10D Return</th>
                    <th>Sample Size</th>
                  </tr>
                </thead>
                <tbody>
                  {(scorecard.scanners || []).map((sc) => (
                    <tr key={sc.engine}>
                      <td style={{ fontWeight: 800, color: '#f8fafc' }}>{sc.engine}</td>
                      <td>{sc.tracked_stocks}</td>
                      <td style={{ color: '#fbbf24' }}>{sc.weight_multiplier}x</td>
                      <td style={{ color: (sc.win_rate_pct ?? 0) >= 60 ? '#00E676' : '#cbd5e1', fontWeight: 800 }}>
                        {sc.win_rate_pct != null ? `${sc.win_rate_pct}%` : '—'}
                      </td>
                      <td style={{ color: (sc.avg_10d_ret_pct ?? 0) >= 0 ? '#00E676' : '#ff5c85', fontWeight: 800 }}>
                        {sc.avg_10d_ret_pct != null ? `${sc.avg_10d_ret_pct >= 0 ? '+' : ''}${sc.avg_10d_ret_pct}%` : '—'}
                      </td>
                      <td style={{ color: '#94a3b8' }}>n={sc.sample_n}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </div>

      {/* ================================================================== */}
      {/* WORKSPACE VIEW D: SINGLE-TICKER 8-COUNCIL DEEP DIVE                */}
      {/* ================================================================== */}
      {workspaceMode === 'deep_dive' && (
      <>
      {/* ------------------------------------------------------------------ */}
      {/* 1. MASTER COMMAND & TICKER RIBBON                                  */}
      {/* ------------------------------------------------------------------ */}
      <div className="agents-header-ribbon">
        <div className="agents-header-top-row">
          <div className="agents-identity">
            <div className="agents-logo-icon">
              <Brain size={24} color="#00F0FF" />
            </div>
            <div className="agents-title-block">
              <h1>
                {ticker} <span className="agents-title-tag">8-COUNCIL OMNI-QUANT AI AGENT v3.0</span>
              </h1>
              <p className="agents-subtitle">
                <span className="agents-pulse-dot" />
                FUSING STAGE/CANSLIM · WYCKOFF VSA · GANN SQ9 · ELLIOTT WAVE · DEALER GEX · 10Y SECTOR FLOW · FUNDAMENTALS · NLP
              </p>
            </div>
          </div>

          <div className="agents-controls">
            <div className="agents-quick-chips">
              {quickTickers.map((t) => (
                <button
                  key={t}
                  type="button"
                  onClick={() => setTicker(t)}
                  className={`agents-chip-btn ${ticker === t ? 'active' : ''}`}
                >
                  {t}
                </button>
              ))}
            </div>

            <form onSubmit={handleSearch} className="agents-search-form">
              <input
                type="text"
                placeholder="Any Ticker (e.g. AVGO)"
                value={searchInput}
                onChange={(e) => setSearchInput(e.target.value.toUpperCase())}
                className="agents-search-input"
              />
              <button type="submit" className="agents-search-btn">
                <Search size={13} />
                Analyze
              </button>
            </form>

            <button
              type="button"
              onClick={() => setShowScannerStrip(!showScannerStrip)}
              className="agents-chip-btn"
              title="Toggle Market-Wide AI Opportunity & Sector Flow Radar"
            >
              <Flame size={13} color="#fbbf24" />
              <span style={{ marginLeft: '4px' }}>{showScannerStrip ? 'Hide Radar' : 'Market Radar'}</span>
            </button>

            <button
              type="button"
              onClick={() => fetchAgentsData(ticker)}
              className="agents-chip-btn"
              title="Refresh 8-Council Swarm Analysis"
            >
              <RefreshCw size={13} />
            </button>

            <button
              type="button"
              onClick={handleDispatchTelegram}
              disabled={dispatching}
              className={`agents-chip-btn agents-dispatch-btn ${dispatchSuccess ? 'success' : ''}`}
              title="Dispatch Trade Blueprint & Alert to Telegram"
            >
              <Radio size={13} className={dispatching ? 'animate-pulse' : ''} />
              <span>{dispatchSuccess ? 'Dispatched ✓' : (dispatching ? 'Sending...' : 'Dispatch Alert')}</span>
            </button>
          </div>
        </div>
      </div>

      {/* ------------------------------------------------------------------ */}
      {/* 1B. MARKET-WIDE AUTONOMOUS OPPORTUNITY & SECTOR ROTATION STRIP     */}
      {/* ------------------------------------------------------------------ */}
      {showScannerStrip && scanner && (
        <div style={{
          display: 'grid',
          gridTemplateColumns: 'repeat(auto-fit, minmax(310px, 1fr))',
          gap: '12px',
          marginBottom: '18px'
        }}>
          {/* Col 1: Top Cross-Engine Bullish Setups */}
          <div style={{
            background: 'rgba(13, 21, 38, 0.92)',
            border: '1px solid rgba(16, 185, 129, 0.3)',
            borderRadius: '12px',
            padding: '12px 14px'
          }}>
            <div style={{ fontSize: '0.74rem', fontWeight: 800, color: '#10b981', marginBottom: '8px', textTransform: 'uppercase', letterSpacing: '0.4px' }}>
              🔥 Autonomous AI Top Bullish Setups (Click to Inspect)
            </div>
            <div style={{ display: 'flex', gap: '6px', flexWrap: 'wrap' }}>
              {(scanner.top_bull_picks || []).map((p, idx) => (
                <button
                  key={idx}
                  onClick={() => p.ticker && setTicker(p.ticker)}
                  style={{
                    background: ticker === p.ticker ? 'rgba(16, 185, 129, 0.25)' : 'rgba(30, 41, 59, 0.7)',
                    border: `1px solid ${ticker === p.ticker ? '#10b981' : 'rgba(16, 185, 129, 0.3)'}`,
                    borderRadius: '8px',
                    padding: '5px 9px',
                    cursor: 'pointer',
                    textAlign: 'left',
                    color: '#f8fafc',
                    fontSize: '0.73rem'
                  }}
                >
                  <div style={{ fontWeight: 900, color: '#34d399', fontFamily: 'monospace' }}>
                    {p.ticker} {p.price ? `$${Number(p.price).toFixed(0)}` : ''}
                  </div>
                  <div style={{ fontSize: '0.65rem', color: '#94a3b8' }}>
                    Score {p.score} • {p.source}
                  </div>
                </button>
              ))}
            </div>
          </div>

          {/* Col 2: 10Y Sector Flow Inflow Leaders */}
          <div style={{
            background: 'rgba(13, 21, 38, 0.92)',
            border: '1px solid rgba(56, 189, 248, 0.3)',
            borderRadius: '12px',
            padding: '12px 14px'
          }}>
            <div style={{ fontSize: '0.74rem', fontWeight: 800, color: '#38bdf8', marginBottom: '8px', textTransform: 'uppercase', letterSpacing: '0.4px' }}>
              🟢 20D Institutional Sector Inflow Leaders
            </div>
            <div style={{ display: 'flex', gap: '6px', flexWrap: 'wrap' }}>
              {(scanner.sector_inflow_leaders || []).map((s, idx) => (
                <button
                  key={idx}
                  onClick={() => setTicker(s.ticker)}
                  style={{
                    background: 'rgba(30, 41, 59, 0.7)',
                    border: '1px solid rgba(56, 189, 248, 0.3)',
                    borderRadius: '8px',
                    padding: '5px 9px',
                    cursor: 'pointer',
                    textAlign: 'left',
                    fontSize: '0.73rem'
                  }}
                >
                  <div style={{ fontWeight: 900, color: '#38bdf8', fontFamily: 'monospace' }}>
                    {s.ticker} ({s.cmf_20d >= 0 ? '+' : ''}{Number(s.cmf_20d).toFixed(3)})
                  </div>
                  <div style={{ fontSize: '0.65rem', color: '#cbd5e1' }}>{s.name}</div>
                </button>
              ))}
            </div>
          </div>

          {/* Col 3: 10Y Sector Flow Distribution / Outflow Warnings */}
          <div style={{
            background: 'rgba(13, 21, 38, 0.92)',
            border: '1px solid rgba(244, 63, 94, 0.3)',
            borderRadius: '12px',
            padding: '12px 14px'
          }}>
            <div style={{ fontSize: '0.74rem', fontWeight: 800, color: '#f43f5e', marginBottom: '8px', textTransform: 'uppercase', letterSpacing: '0.4px' }}>
              🔻 Heavy Sector Distribution / Outflow Warnings
            </div>
            <div style={{ display: 'flex', gap: '6px', flexWrap: 'wrap' }}>
              {(scanner.sector_outflow_warnings || []).map((s, idx) => (
                <button
                  key={idx}
                  onClick={() => setTicker(s.ticker)}
                  style={{
                    background: 'rgba(30, 41, 59, 0.7)',
                    border: '1px solid rgba(244, 63, 94, 0.35)',
                    borderRadius: '8px',
                    padding: '5px 9px',
                    cursor: 'pointer',
                    textAlign: 'left',
                    fontSize: '0.73rem'
                  }}
                >
                  <div style={{ fontWeight: 900, color: '#fda4af', fontFamily: 'monospace' }}>
                    {s.ticker} ({s.cmf_20d >= 0 ? '+' : ''}{Number(s.cmf_20d).toFixed(3)})
                  </div>
                  <div style={{ fontSize: '0.65rem', color: '#94a3b8' }}>{s.name}</div>
                </button>
              ))}
            </div>
          </div>
        </div>
      )}

      {loading && (
        <div style={{ textAlign: 'center', padding: '60px 20px', color: '#00F0FF', fontFamily: 'monospace' }}>
          <Sparkles size={32} style={{ animation: 'agentsPulse 1.5s infinite' }} />
          <div style={{ marginTop: '16px', fontSize: '14px', fontWeight: 700 }}>
            COORDINATING 8-COUNCIL OMNI-QUANT AI SWARM FOR {ticker}...
          </div>
          <div style={{ fontSize: '11px', color: '#94a3b8', marginTop: '6px' }}>
            Auditing Weinstein 12-Stage, Wyckoff VSA, W.D. Gann Sq9, Dealer GEX, SQLite Options OI & 10Y Sector Flow
          </div>
        </div>
      )}

      {error && (
        <div style={{ background: 'rgba(244, 63, 94, 0.1)', border: '1px solid rgba(244, 63, 94, 0.3)', padding: '16px', borderRadius: '10px', color: '#f43f5e', marginBottom: '20px', fontFamily: 'monospace' }}>
          ⚠️ Autonomous Swarm Exception: {error}
        </div>
      )}

      {!loading && !error && data && (
        <>
          {/* ------------------------------------------------------------------ */}
          {/* 2. CHIEF AI COUNCIL HERO BRIEFING & BULL/BEAR DEBATE ARENA         */}
          {/* ------------------------------------------------------------------ */}
          <div className="agents-council-hero">
            <div className="agents-hero-layout">
              {/* Left: Conviction Gauge, Verdict & 8-Council Vote Tally */}
              <div className="agents-conviction-box">
                <div className="agents-conviction-lbl">8-Council Conviction</div>
                <div className="agents-conviction-circle">
                  <span className="agents-conviction-num">{briefing.master_conviction_score || 70}</span>
                  <span className="agents-conviction-pct">/ 100</span>
                </div>
                <div className={`agents-verdict-badge ${briefing.verdict_color || 'cyan'}`}>
                  {briefing.verdict_title || 'TACTICAL WATCH'}
                </div>
                <div style={{ display: 'flex', gap: '6px', marginTop: '10px', fontSize: '0.7rem', fontFamily: 'monospace', fontWeight: 800 }}>
                  <span style={{ color: '#10b981', background: 'rgba(16,185,129,0.14)', padding: '2px 6px', borderRadius: '4px' }}>
                    {voteTally.bullish} BULL
                  </span>
                  <span style={{ color: '#fbbf24', background: 'rgba(251,191,36,0.14)', padding: '2px 6px', borderRadius: '4px' }}>
                    {voteTally.neutral} NEUT
                  </span>
                  <span style={{ color: '#f43f5e', background: 'rgba(244,63,94,0.14)', padding: '2px 6px', borderRadius: '4px' }}>
                    {voteTally.bearish} BEAR
                  </span>
                </div>
              </div>

              {/* Right: Executive Briefing & Bull vs Bear Debate */}
              <div className="agents-hero-briefing-body">
                <div className="agents-hero-top-meta">
                  <div className="agents-spot-cluster">
                    <span style={{ fontSize: '11px', color: '#94a3b8', textTransform: 'uppercase', fontFamily: 'monospace' }}>
                      Spot Price
                    </span>
                    <span className="agents-spot-val">${data.spot_price?.toFixed(2)}</span>
                    <span className={`agents-change-pill ${(data.change_24h_pct || 0) >= 0 ? 'pos' : 'neg'}`}>
                      {(data.change_24h_pct || 0) >= 0 ? '+' : ''}{data.change_24h_pct}%
                    </span>
                  </div>

                  <div className="agents-meta-pills">
                    <div className="agents-pill">
                      <Radio size={12} color="#00F0FF" />
                      <span>Posture: {briefing.verdict_posture || 'NEUTRAL'}</span>
                    </div>
                    <div className="agents-pill">
                      <Crosshair size={12} color="#00E676" />
                      <span>R:R: {briefing.risk_reward_ratio || '1 : 2.5'}</span>
                    </div>
                    <button
                      type="button"
                      onClick={() => setActiveTab('ask_council')}
                      style={{
                        background: 'rgba(0, 240, 255, 0.16)',
                        border: '1px solid #00F0FF',
                        color: '#00F0FF',
                        borderRadius: '999px',
                        padding: '4px 12px',
                        fontSize: '0.73rem',
                        fontWeight: 800,
                        cursor: 'pointer',
                        display: 'flex',
                        alignItems: 'center',
                        gap: '5px'
                      }}
                    >
                      <Bot size={13} /> Ask AI Council Q&A ↗
                    </button>
                  </div>
                </div>

                <p className="agents-executive-summary">
                  {briefing.executive_summary}
                </p>

                {/* Head-to-Head Bull vs. Bear Debate Arena */}
                <div style={{
                  display: 'grid',
                  gridTemplateColumns: 'repeat(auto-fit, minmax(290px, 1fr))',
                  gap: '10px',
                  marginTop: '10px'
                }}>
                  <div style={{
                    background: 'rgba(16, 185, 129, 0.07)',
                    border: '1px solid rgba(16, 185, 129, 0.3)',
                    borderRadius: '9px',
                    padding: '10px 12px'
                  }}>
                    <div style={{ fontSize: '0.74rem', fontWeight: 800, color: '#10b981', marginBottom: '5px' }}>
                      🐂 BULL COUNCIL THESIS (SUPPORTING EVIDENCE)
                    </div>
                    <ul style={{ margin: 0, paddingLeft: '16px', fontSize: '0.74rem', color: '#cbd5e1', lineHeight: 1.45 }}>
                      {(briefing.bull_points || []).map((pt, i) => (
                        <li key={i} style={{ marginBottom: '3px' }}>{pt}</li>
                      ))}
                    </ul>
                  </div>

                  <div style={{
                    background: 'rgba(244, 63, 94, 0.07)',
                    border: '1px solid rgba(244, 63, 94, 0.3)',
                    borderRadius: '9px',
                    padding: '10px 12px'
                  }}>
                    <div style={{ fontSize: '0.74rem', fontWeight: 800, color: '#f43f5e', marginBottom: '5px', display: 'flex', alignItems: 'center', gap: '5px' }}>
                      <AlertTriangle size={13} color="#f43f5e" /> CHIEF SKEPTIC / BEAR THESIS (RISK VECTORS)
                    </div>
                    <ul style={{ margin: 0, paddingLeft: '16px', fontSize: '0.74rem', color: '#fda4af', lineHeight: 1.45 }}>
                      {(briefing.bear_points || [briefing.chief_skeptic]).filter(Boolean).map((pt, i) => (
                        <li key={i} style={{ marginBottom: '3px' }}>{pt}</li>
                      ))}
                    </ul>
                  </div>
                </div>
              </div>
            </div>
          </div>

          {/* ------------------------------------------------------------------ */}
          {/* 3. MULTI-HORIZON TRADE BLUEPRINT + OPTIONS STRATEGY + KEY LEVELS   */}
          {/* ------------------------------------------------------------------ */}
          {blueprint && blueprint.action && (
            <div className="agents-blueprint-card">
              <div className="agents-blueprint-header">
                <div className="agents-bp-title-wrap">
                  <Crosshair size={16} color="#00E676" />
                  <span className="agents-bp-title">Multi-Engine Trade Execution & Options Blueprint</span>
                  <span className="agents-bp-action-pill">{blueprint.action}</span>
                </div>
                <span style={{ fontSize: '11px', color: '#94a3b8', fontFamily: 'monospace' }}>
                  Sizing: {blueprint.suggested_sizing}
                </span>
              </div>

              <div className="agents-bp-grid">
                <div className="agents-bp-tile highlight">
                  <span className="agents-bp-tile-lbl">Entry Corridor</span>
                  <span className="agents-bp-tile-val cyan">
                    ${blueprint.entry_zone_min} ── ${blueprint.entry_zone_max}
                  </span>
                  <span className="agents-bp-tile-sub cyan">AVWAP / 10-EMA / Gann S1</span>
                </div>

                <div className="agents-bp-tile">
                  <span className="agents-bp-tile-lbl">Invalidation Stop</span>
                  <span className="agents-bp-tile-val rose">${blueprint.stop_loss}</span>
                  <span className="agents-bp-tile-sub rose">{blueprint.stop_loss_pct}% structural risk</span>
                </div>

                <div className="agents-bp-tile">
                  <span className="agents-bp-tile-lbl">Target 1 (Gann Sq9 R1)</span>
                  <span className="agents-bp-tile-val green">${blueprint.target_1}</span>
                  <span className="agents-bp-tile-sub green">+{blueprint.target_1_pct}% upside</span>
                </div>

                <div className="agents-bp-tile">
                  <span className="agents-bp-tile-lbl">Target 2 (Call Wall / R2)</span>
                  <span className="agents-bp-tile-val green">${blueprint.target_2}</span>
                  <span className="agents-bp-tile-sub green">+{blueprint.target_2_pct}% extension</span>
                </div>

                <div className="agents-bp-tile">
                  <span className="agents-bp-tile-lbl">Risk : Reward</span>
                  <span className="agents-bp-tile-val">{blueprint.risk_reward_ratio}</span>
                  <span className="agents-bp-tile-sub green">Asymmetric Edge</span>
                </div>

                <div className="agents-bp-tile">
                  <span className="agents-bp-tile-lbl">AI Options Play</span>
                  <span className="agents-bp-tile-val" style={{ fontSize: '11.5px', color: '#fbbf24' }}>
                    {blueprint.options_strategy?.structure || 'Vertical Spread'}
                  </span>
                  <span className="agents-bp-tile-sub cyan">{blueprint.options_strategy?.strategy_name || 'GEX Aligned'}</span>
                </div>
              </div>

              {/* Unified Cross-Engine Key Price Levels Strip */}
              {blueprint.key_levels && (
                <div style={{
                  display: 'flex',
                  justifyContent: 'space-between',
                  alignItems: 'center',
                  flexWrap: 'wrap',
                  gap: '8px',
                  background: 'rgba(9, 14, 28, 0.85)',
                  border: '1px solid rgba(148, 163, 184, 0.16)',
                  borderRadius: '8px',
                  padding: '8px 12px',
                  marginTop: '10px',
                  fontSize: '0.73rem',
                  fontFamily: 'monospace'
                }}>
                  <span style={{ color: '#94a3b8', fontWeight: 800 }}>CROSS-ENGINE KEY LEVELS:</span>
                  <span style={{ color: '#f43f5e' }}>Put Wall: <strong>${blueprint.key_levels.put_wall}</strong></span>
                  <span style={{ color: '#fb7185' }}>Gann S1: <strong>${blueprint.key_levels.sq9_s1}</strong></span>
                  <span style={{ color: '#fbbf24' }}>21-EMA: <strong>${blueprint.key_levels.ema21}</strong></span>
                  <span style={{ color: '#38bdf8' }}>AVWAP: <strong>${blueprint.key_levels.avwap}</strong></span>
                  <span style={{ color: '#ffffff', background: 'rgba(56,189,248,0.2)', padding: '2px 6px', borderRadius: '4px' }}>
                    SPOT: <strong>${blueprint.key_levels.spot}</strong>
                  </span>
                  <span style={{ color: '#34d399' }}>Gann R1: <strong>${blueprint.key_levels.sq9_r1}</strong></span>
                  <span style={{ color: '#10b981' }}>Call Wall: <strong>${blueprint.key_levels.call_wall}</strong></span>
                  <span style={{ color: '#a855f7' }}>Gann R2: <strong>${blueprint.key_levels.sq9_r2}</strong></span>
                </div>
              )}

              {(blueprint.time_invalidation || blueprint.volume_invalidation) && (
                <div className="agents-inval-strip" style={{ marginTop: '10px' }}>
                  {blueprint.time_invalidation && (
                    <div className="agents-inval-item">
                      <Clock size={13} color="#00F0FF" />
                      <span><strong>Gann Time Invalidation:</strong> {blueprint.time_invalidation}</span>
                    </div>
                  )}
                  {blueprint.volume_invalidation && (
                    <div className="agents-inval-item">
                      <Activity size={13} color="#f43f5e" />
                      <span><strong>Volume / GEX Stop:</strong> {blueprint.volume_invalidation}</span>
                    </div>
                  )}
                </div>
              )}
            </div>
          )}

          {/* ------------------------------------------------------------------ */}
          {/* 4. NAVIGATION TABS                                                 */}
          {/* ------------------------------------------------------------------ */}
          <div className="agents-tabs-bar" style={{ flexWrap: 'wrap' }}>
            <button
              type="button"
              onClick={() => setActiveTab('overview')}
              className={`agents-tab-btn ${activeTab === 'overview' ? 'active' : ''}`}
            >
              <Brain size={14} />
              8-Agent Specialist Swarm ({agents.length})
            </button>
            <button
              type="button"
              onClick={() => setActiveTab('ask_council')}
              className={`agents-tab-btn ${activeTab === 'ask_council' ? 'active' : ''}`}
            >
              <Bot size={14} />
              Ask the AI Council (Interactive Q&A) 🤖
            </button>
            <button
              type="button"
              onClick={() => setActiveTab('confluence')}
              className={`agents-tab-btn ${activeTab === 'confluence' ? 'active' : ''}`}
            >
              <Layers size={14} />
              8-Axis Octagonal Radar & Matrix 🧠
            </button>
            <button
              type="button"
              onClick={() => setActiveTab('whale_flow')}
              className={`agents-tab-btn ${activeTab === 'whale_flow' ? 'active' : ''}`}
            >
              <Zap size={14} />
              Whale Options & GEX Tape 🐋
            </button>
            <button
              type="button"
              onClick={() => setActiveTab('social_feed')}
              className={`agents-tab-btn ${activeTab === 'social_feed' ? 'active' : ''}`}
            >
              <MessageSquare size={14} />
              Social & News Catalysts 💬
            </button>
          </div>

          {/* ------------------------------------------------------------------ */}
          {/* TAB 1: 8-AGENT SPECIALIST SWARM GRID                               */}
          {/* ------------------------------------------------------------------ */}
          {activeTab === 'overview' && (
            <div className="agents-swarm-grid">
              {agents.map((ag) => (
                <div key={ag.id} className="agents-card">
                  <div className="agents-card-top">
                    <div className="agents-card-identity">
                      <div className="agents-card-icon-box">
                        {getAgentIcon(ag.id)}
                      </div>
                      <div className="agents-card-title-wrap">
                        <h3>{ag.name}</h3>
                        <p className="agents-card-role">{ag.role}</p>
                      </div>
                    </div>
                    <span className={`agents-card-stance ${ag.stance}`}>
                      {ag.stance?.replace('_', ' ')}
                    </span>
                  </div>

                  <div className="agents-card-meter-row">
                    <span style={{ color: '#94a3b8' }}>Conviction</span>
                    <div className="agents-meter-bar-track">
                      <div
                        className="agents-meter-bar-fill"
                        style={{
                          width: `${ag.score}%`,
                          background: ag.score >= 70 ? '#10b981' : ag.score >= 50 ? '#00F0FF' : '#f43f5e'
                        }}
                      />
                    </div>
                    <span style={{ color: '#00F0FF', fontWeight: 800 }}>{ag.score}% ({ag.weight})</span>
                  </div>

                  <div className="agents-card-headline">
                    {ag.headline}
                  </div>

                  <ul className="agents-card-findings">
                    {ag.findings?.map((f, i) => (
                      <li key={i}>{f}</li>
                    ))}
                  </ul>

                  {ag.metrics && Object.keys(ag.metrics).length > 0 && (
                    <div className="agents-card-metrics-strip">
                      {Object.entries(ag.metrics).map(([k, v]) => (
                        <div key={k} className="agents-mini-metric">
                          <span className="agents-mini-metric-lbl">{k}</span>
                          <span className="agents-mini-metric-val">{v}</span>
                        </div>
                      ))}
                    </div>
                  )}

                  {ag.telemetry && Object.keys(ag.telemetry).length > 0 && (
                    <div className="agents-card-telemetry-section">
                      <button
                        type="button"
                        onClick={() => toggleTelemetry(ag.id)}
                        className="agents-telemetry-toggle-btn"
                      >
                        <span>Quant Telemetry & Engine Math</span>
                        {expandedTelemetry[ag.id] ? <ChevronUp size={12} /> : <ChevronDown size={12} />}
                      </button>

                      {expandedTelemetry[ag.id] && (
                        <div className="agents-telemetry-drawer">
                          <div className="agents-telemetry-grid">
                            {Object.entries(ag.telemetry).map(([tk, tv]) => (
                              <div key={tk} className="agents-telemetry-chip">
                                <span className="agents-telemetry-lbl">{tk}</span>
                                <span className="agents-telemetry-val">{tv}</span>
                              </div>
                            ))}
                          </div>
                        </div>
                      )}
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}

          {/* ------------------------------------------------------------------ */}
          {/* TAB 2: INTERACTIVE ASK THE 8-AGENT AI COUNCIL TERMINAL             */}
          {/* ------------------------------------------------------------------ */}
          {activeTab === 'ask_council' && (
            <div className="agents-panel" style={{ padding: '18px' }}>
              <div style={{ marginBottom: '14px' }}>
                <h3 style={{ margin: '0 0 6px 0', color: '#f8fafc', fontSize: '1rem', display: 'flex', alignItems: 'center', gap: '8px' }}>
                  <Bot size={18} color="#00F0FF" /> Interactive 8-Council AI Market Agent Q&A ({ticker})
                </h3>
                <p style={{ margin: 0, fontSize: '0.8rem', color: '#94a3b8' }}>
                  Click any institutional prompt below or ask your own question to query the live Stage/CANSLIM, Wyckoff, W.D. Gann, Options GEX, and 10-Year Sector Flow engines.
                </p>
              </div>

              {/* Instant Prompt Pills */}
              <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap', marginBottom: '14px' }}>
                {(briefing.qa_knowledge || []).map((item, idx) => (
                  <button
                    key={idx}
                    type="button"
                    onClick={() => handleAskQuestion(item.q)}
                    style={{
                      background: 'rgba(56, 189, 248, 0.12)',
                      border: '1px solid rgba(56, 189, 248, 0.38)',
                      color: '#38bdf8',
                      borderRadius: '8px',
                      padding: '7px 12px',
                      fontSize: '0.76rem',
                      fontWeight: 700,
                      cursor: 'pointer',
                      textAlign: 'left'
                    }}
                  >
                    💬 {item.q}
                  </button>
                ))}
              </div>

              {/* Chat Conversation Stream */}
              <div style={{
                background: 'rgba(9, 14, 28, 0.9)',
                border: '1px solid rgba(148, 163, 184, 0.2)',
                borderRadius: '10px',
                padding: '14px',
                maxHeight: '360px',
                overflowY: 'auto',
                display: 'flex',
                flexDirection: 'column',
                gap: '10px',
                marginBottom: '12px'
              }}>
                {chatHistory.map((msg, idx) => (
                  <div
                    key={idx}
                    style={{
                      alignSelf: msg.role === 'user' ? 'flex-end' : 'flex-start',
                      maxWidth: '88%',
                      background: msg.role === 'user' ? 'rgba(56, 189, 248, 0.2)' : 'rgba(30, 41, 59, 0.78)',
                      border: `1px solid ${msg.role === 'user' ? '#38bdf8' : 'rgba(148, 163, 184, 0.25)'}`,
                      borderRadius: '10px',
                      padding: '10px 14px',
                      fontSize: '0.8rem',
                      color: '#f8fafc',
                      lineHeight: 1.5,
                      whiteSpace: 'pre-line'
                    }}
                  >
                    {msg.title && (
                      <div style={{ fontSize: '0.72rem', fontWeight: 800, color: '#00F0FF', marginBottom: '4px' }}>
                        🧠 {msg.title}
                      </div>
                    )}
                    {msg.text}
                  </div>
                ))}
              </div>

              {/* Custom Input Form */}
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  handleAskQuestion(customQuestion);
                }}
                style={{ display: 'flex', gap: '8px' }}
              >
                <input
                  type="text"
                  value={customQuestion}
                  onChange={(e) => setCustomQuestion(e.target.value)}
                  placeholder={`Ask the 8-Agent Council anything about ${ticker} (e.g., "What are the Gann & Options targets?", "Where is my stop loss?")...`}
                  style={{
                    flex: 1,
                    background: 'rgba(15, 23, 42, 0.9)',
                    border: '1px solid rgba(56, 189, 248, 0.35)',
                    borderRadius: '8px',
                    padding: '10px 14px',
                    color: '#f8fafc',
                    fontSize: '0.82rem'
                  }}
                />
                <button
                  type="submit"
                  style={{
                    background: 'linear-gradient(135deg, #0284c7, #00F0FF)',
                    border: 'none',
                    borderRadius: '8px',
                    padding: '0 18px',
                    color: '#060910',
                    fontWeight: 900,
                    fontSize: '0.8rem',
                    cursor: 'pointer',
                    display: 'flex',
                    alignItems: 'center',
                    gap: '6px'
                  }}
                >
                  <Send size={14} /> Ask Council
                </button>
              </form>
            </div>
          )}

          {/* ------------------------------------------------------------------ */}
          {/* TAB 3: 8-AXIS OCTAGONAL CONFLUENCE MATRIX                          */}
          {/* ------------------------------------------------------------------ */}
          {activeTab === 'confluence' && (
            <div className="agents-panel">
              <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: '16px', flexWrap: 'wrap', gap: '10px' }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
                  <Layers size={18} color="#00F0FF" />
                  <h3 style={{ margin: 0, fontSize: '15px', color: '#fff' }}>
                    8-Council Multi-Engine Consensus & Confluence Voting Matrix
                  </h3>
                </div>
                <div className="agents-pill">
                  <span>Swarm Convergence: {briefing.master_conviction_score || 70}% Conviction</span>
                </div>
              </div>

              {renderConfluenceRadar()}

              <div className="agents-table-wrap">
                <table className="agents-data-table agents-matrix-table">
                  <thead>
                    <tr>
                      <th>Specialist Quant Council</th>
                      <th>Model Weight</th>
                      <th>Individual Stance</th>
                      <th>Confidence Score</th>
                      <th>Cross-Engine Alignment</th>
                    </tr>
                  </thead>
                  <tbody>
                    {confluence.map((c, i) => (
                      <tr key={i}>
                        <td style={{ fontWeight: 700, color: '#fff' }}>{c.agent}</td>
                        <td style={{ color: '#94a3b8' }}>{c.weight}</td>
                        <td>
                          <span className={`agents-card-stance ${c.signal}`}>
                            {c.signal?.replace('_', ' ')}
                          </span>
                        </td>
                        <td style={{ fontWeight: 800, color: '#00F0FF' }}>{c.confidence}</td>
                        <td>
                          <span style={{ color: c.alignment === 'HIGH_CONFLUENCE' ? '#00E676' : c.alignment === 'ALIGNED' ? '#38bdf8' : '#f59e0b', fontWeight: 700 }}>
                            {c.alignment?.replace('_', ' ')}
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {/* ------------------------------------------------------------------ */}
          {/* TAB 4: WHALE OPTIONS RADAR                                         */}
          {/* ------------------------------------------------------------------ */}
          {activeTab === 'whale_flow' && (
            <div className="agents-panel">
              <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: '16px', flexWrap: 'wrap', gap: '10px' }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
                  <Zap size={18} color="#00F0FF" />
                  <h3 style={{ margin: 0, fontSize: '15px', color: '#fff' }}>
                    Institutional Unusual Options Sweeps, GEX Walls & Multi-Day OI Tape
                  </h3>
                </div>
                <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap' }}>
                  <span className="agents-pill">
                    Call Wall: {agents.find((a) => a.id === 'options_whale')?.metrics?.['Call Wall'] || 'N/A'}
                  </span>
                  <span className="agents-pill">
                    Put Wall: {agents.find((a) => a.id === 'options_whale')?.metrics?.['Put Wall'] || 'N/A'}
                  </span>
                  <span className="agents-pill">
                    5D Call OI Δ: {agents.find((a) => a.id === 'options_whale')?.metrics?.['5D Call OI Δ'] || 'N/A'}
                  </span>
                </div>
              </div>

              {unusualOptions.length > 0 ? (
                <div className="agents-table-wrap">
                  <table className="agents-data-table">
                    <thead>
                      <tr>
                        <th>Type</th>
                        <th>Strike</th>
                        <th>Expiration</th>
                        <th>Volume</th>
                        <th>Open Interest</th>
                        <th>Vol / OI Ratio</th>
                        <th>Action Signal</th>
                      </tr>
                    </thead>
                    <tbody>
                      {unusualOptions.map((opt, i) => (
                        <tr key={i}>
                          <td>
                            <span className={`agents-card-stance ${opt.type === 'CALL' ? 'BULLISH' : 'BEARISH'}`}>
                              {opt.type || 'CALL'}
                            </span>
                          </td>
                          <td style={{ fontWeight: 800, color: '#fff' }}>${opt.strike}</td>
                          <td>{opt.exp || 'Near-Term'}</td>
                          <td>{opt.vol?.toLocaleString()}</td>
                          <td>{opt.oi?.toLocaleString()}</td>
                          <td style={{ color: opt.ratio >= 3 ? '#00F0FF' : '#fff', fontWeight: 700 }}>
                            {opt.ratio}x
                          </td>
                          <td>
                            <span style={{ color: opt.type === 'CALL' ? '#00E676' : '#f43f5e', fontWeight: 700 }}>
                              {opt.type === 'CALL' ? 'Aggressive Bull Sweep' : 'Institutional Put Hedge'}
                            </span>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : (
                <p style={{ color: '#64748b', textAlign: 'center', padding: '30px' }}>
                  No extreme unusual options sweeps detected in the current cycle.
                </p>
              )}
            </div>
          )}

          {/* ------------------------------------------------------------------ */}
          {/* TAB 5: SOCIAL SENTIMENT & NEWS CATALYSTS STREAM                    */}
          {/* ------------------------------------------------------------------ */}
          {activeTab === 'social_feed' && (
            <div>
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))', gap: '12px', marginBottom: '16px' }}>
                <div className="agents-bp-tile highlight">
                  <span className="agents-bp-tile-lbl">Social Bull / Bear Ratio</span>
                  <span className="agents-bp-tile-val cyan">{surge.bullish_percent || 65}% Bullish</span>
                  <span className="agents-bp-tile-sub green">Multi-Feed Polarity</span>
                </div>
                <div className="agents-bp-tile">
                  <span className="agents-bp-tile-lbl">Social Surge Level</span>
                  <span className="agents-bp-tile-val">{surge.surge_level || 50}/100</span>
                  <span className="agents-bp-tile-sub cyan">Attention Velocity</span>
                </div>
                <div className="agents-bp-tile">
                  <span className="agents-bp-tile-lbl">Retail FOMO Risk</span>
                  <span className="agents-bp-tile-val green">
                    {agents.find((a) => a.id === 'sentiment')?.metrics?.['FOMO Risk'] || 'Low'}
                  </span>
                  <span className="agents-bp-tile-sub green">Contrarian Crowding Check</span>
                </div>
              </div>

              <div className="agents-feeds-grid">
                <div className="agents-feed-col">
                  <div className="agents-feed-col-header">
                    <h4>Reddit /r/wallstreetbets</h4>
                    <span className="agents-title-tag">Reddit</span>
                  </div>
                  <ul className="agents-feed-list">
                    {reddit.map((item, i) => (
                      <li key={i} className="agents-feed-item">{item}</li>
                    ))}
                  </ul>
                </div>

                <div className="agents-feed-col">
                  <div className="agents-feed-col-header">
                    <h4>StockTwits Stream</h4>
                    <span className="agents-title-tag">StockTwits</span>
                  </div>
                  <ul className="agents-feed-list">
                    {stocktwits.map((item, i) => (
                      <li key={i} className="agents-feed-item">{item}</li>
                    ))}
                  </ul>
                </div>

                <div className="agents-feed-col">
                  <div className="agents-feed-col-header">
                    <h4>Verified News Catalysts</h4>
                    <span className="agents-title-tag">Headlines</span>
                  </div>
                  <ul className="agents-feed-list">
                    {news.map((item, i) => (
                      <li key={i} className="agents-feed-item" style={{ borderLeft: '2px solid #00F0FF' }}>
                        {item}
                      </li>
                    ))}
                  </ul>
                </div>
              </div>
            </div>
          )}
        </>
      )}
      </>
      )}
    </div>
  );
}
