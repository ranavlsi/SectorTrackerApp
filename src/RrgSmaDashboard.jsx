import React, { useState, useEffect, useMemo, useRef } from 'react';
import {
  Activity, RefreshCw, Download, ShieldAlert, TrendingUp,
  Award, FlaskConical, Target, ChevronRight, AlertTriangle
} from 'lucide-react';
import './RrgSmaDashboard.css';

const QUAD_COLORS = {
  Leading: '#10b981',
  Improving: '#38bdf8',
  Weakening: '#fbbf24',
  Lagging: '#ef4444',
};

function SparklineSvg({ values = [], color = '#10b981' }) {
  if (!Array.isArray(values) || values.length < 2) {
    return <span className="brg-muted">—</span>;
  }
  const mn = Math.min(...values);
  const mx = Math.max(...values);
  const span = Math.max(mx - mn, 1e-6);
  const w = 68;
  const h = 20;
  const pts = values.map((v, i) => {
    const x = (i / (values.length - 1)) * w;
    const y = h - 2 - ((v - mn) / span) * (h - 4);
    return `${x.toFixed(1)},${y.toFixed(1)}`;
  }).join(' ');
  return (
    <svg width={w} height={h} viewBox={`0 0 ${w} ${h}`} className="brg-spark">
      <polyline fill="none" stroke={color} strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" points={pts} />
    </svg>
  );
}

export default function RrgSmaDashboard({ onTickerClick }) {
  const [payload, setPayload] = useState(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);

  const [subTab, setSubTab] = useState('brg'); // 'brg' | 'leaders' | 'proof'
  const [timeframe, setTimeframe] = useState('daily'); // 'daily' | 'weekly'
  const [scope, setScope] = useState('sectors'); // 'sectors' | 'themes' | 'sizes'
  const [normMode, setNormMode] = useState('relative'); // 'relative' | 'absolute'
  const [weightMode, setWeightMode] = useState('ew'); // 'ew' | 'capw'
  const [tailLen, setTailLen] = useState(8);
  const [dateIdxOffset, setDateIdxOffset] = useState(0); // 0 = latest bar
  const [selectedGroup, setSelectedGroup] = useState(null);

  // Leader controls
  const [leaderView, setLeaderView] = useState('top20'); // 'top20' | 'by_group'
  const [excludeHighTopProb, setExcludeHighTopProb] = useState(true);
  const [leaderPbpeMap, setLeaderPbpeMap] = useState({});
  const [leaderPbpeLoading, setLeaderPbpeLoading] = useState(false);
  const [onlyPbpeHigh, setOnlyPbpeHigh] = useState(false);

  // Constituent Stock Quadrant controls (click any ETF/group to inspect all its stocks)
  const [constData, setConstData] = useState(null);
  const [constLoading, setConstLoading] = useState(false);
  const [constQuadFilter, setConstQuadFilter] = useState('ALL');
  const [constSearch, setConstSearch] = useState('');
  const [showAllStockLabels, setShowAllStockLabels] = useState(false);

  const [plotlyReady, setPlotlyReady] = useState(Boolean(typeof window !== 'undefined' && window.Plotly));
  const brgPlotRef = useRef(null);
  const drillPlotRef = useRef(null);
  const constPlotRef = useRef(null);
  const constPanelRef = useRef(null);
  const iterPlotRef = useRef(null);
  const tradeoffPlotRef = useRef(null);

  useEffect(() => {
    if (plotlyReady) return undefined;
    const id = setInterval(() => {
      if (typeof window !== 'undefined' && window.Plotly) {
        setPlotlyReady(true);
        clearInterval(id);
      }
    }, 150);
    return () => clearInterval(id);
  }, [plotlyReady]);

  const loadData = () => {
    setLoading(true);
    fetch('/api/rrg_sma')
      .then((r) => (r.ok ? r.json() : fetch('/rrg_sma_data.json?t=' + Date.now()).then((rf) => rf.json())))
      .then((d) => {
        if (d?.variants) setPayload(d);
        setLoading(false);
      })
      .catch(() => {
        fetch('/rrg_sma_data.json?t=' + Date.now())
          .then((r) => r.json())
          .then((d) => {
            if (d?.variants) setPayload(d);
            setLoading(false);
          })
          .catch(() => setLoading(false));
      });
  };

  useEffect(() => {
    loadData();
  }, []);

  const scoreLeaderStocksPbpe = async (leadersPayload) => {
    const lObj = leadersPayload || payload?.leaders;
    if (!lObj) return;
    const tickersSet = new Set();
    (lObj.top_20 || []).forEach((l) => l?.ticker && tickersSet.add(l.ticker));
    (lObj.group_leaders || []).forEach((g) => (g.leaders || []).forEach((l) => l?.ticker && tickersSet.add(l.ticker)));
    const tickers = Array.from(tickersSet).slice(0, 60);
    if (!tickers.length) return;
    setLeaderPbpeLoading(true);
    try {
      const res = await fetch('/api/pbpe/scan', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ tickers, tf: '1D', live_gex: false }),
      });
      if (res.ok) {
        const json = await res.json();
        if (json?.results) setLeaderPbpeMap(json.results);
      }
    } catch (_) {
      /* non-fatal */
    } finally {
      setLeaderPbpeLoading(false);
    }
  };

  useEffect(() => {
    if (subTab === 'leaders' && payload?.leaders && Object.keys(leaderPbpeMap).length === 0) {
      scoreLeaderStocksPbpe(payload.leaders);
    }
  }, [subTab, payload]);

  const handleRefresh = async () => {
    if (refreshing) return;
    setRefreshing(true);
    try {
      const r = await fetch('/api/rrg_sma?refresh=1', { method: 'POST' });
      if (r.ok) {
        const d = await r.json();
        if (d?.variants) setPayload(d);
      }
    } catch (err) {
      console.error('BRG refresh error:', err);
    } finally {
      setRefreshing(false);
    }
  };

  // Resolve variant key safely (weekly only computes ew, so fallback ew gracefully)
  const resolvedWeight = timeframe === 'weekly' ? 'ew' : weightMode;
  const variantKey = `${timeframe}__${scope}__${normMode}__${resolvedWeight}`;
  const activeVariant = useMemo(() => {
    if (!payload?.variants) return null;
    return payload.variants[variantKey] || payload.variants[`${timeframe}__${scope}__${normMode}__ew`] || payload.variants['daily__sectors__relative__ew'];
  }, [payload, variantKey, timeframe, scope, normMode]);

  // Also grab daily__sectors__relative__ew group drilldown & analog fallback when in weekly/themes/capw
  const drillSourceVariant = useMemo(() => {
    if (!payload?.variants) return null;
    return payload.variants[`daily__${scope}__relative__ew`] || activeVariant;
  }, [payload, scope, activeVariant]);

  const tailDates = activeVariant?.dates || [];
  const activeDateIdx = Math.max(0, tailDates.length - 1 - dateIdxOffset);
  const activeDateStr = tailDates[activeDateIdx] || payload?.trade_date || '—';

  useEffect(() => {
    if (!activeVariant?.ranked?.length) return;
    if (!selectedGroup || !activeVariant.groups[selectedGroup]) {
      setSelectedGroup(activeVariant.ranked[0].group);
    }
  }, [activeVariant, selectedGroup]);

  // Fetch constituent stocks in 4-quadrant space whenever selectedGroup or timeframe changes
  useEffect(() => {
    setConstQuadFilter('ALL');
    setConstSearch('');
  }, [selectedGroup]);

  useEffect(() => {
    if (!selectedGroup || subTab !== 'brg') return undefined;
    let active = true;
    setConstLoading(true);
    fetch(`/api/rrg_sma/group_stocks?group=${encodeURIComponent(selectedGroup)}&tf=${timeframe}`)
      .then((r) => (r.ok ? r.json() : null))
      .then((d) => {
        if (active && d && Array.isArray(d.stocks)) setConstData(d);
        if (active) setConstLoading(false);
      })
      .catch(() => {
        if (active) setConstLoading(false);
      });
    return () => { active = false; };
  }, [selectedGroup, timeframe, subTab]);

  const filteredConstStocks = useMemo(() => {
    if (!constData?.stocks) return [];
    const q = constSearch.trim().toUpperCase();
    return constData.stocks.filter((s) => {
      if (constQuadFilter !== 'ALL' && s.quadrant !== constQuadFilter) return false;
      if (q && !s.ticker.includes(q) && !String(s.company || '').toUpperCase().includes(q)) return false;
      return true;
    });
  }, [constData, constQuadFilter, constSearch]);

  // =========================================================================
  // PLOTLY 2B: CONSTITUENT STOCKS QUADRANT FOR SELECTED ETF / GROUP
  // =========================================================================
  useEffect(() => {
    if (!plotlyReady || !constPlotRef.current || subTab !== 'brg' || !filteredConstStocks.length) return undefined;
    const Plotly = window.Plotly;
    const el = constPlotRef.current;

    const stocks = filteredConstStocks;
    const autoShowAll = stocks.length <= 48 || showAllStockLabels;
    const labelTickers = autoShowAll
      ? new Set(stocks.map((s) => s.ticker))
      : new Set([...stocks].sort((a, b) => b.distance - a.distance).slice(0, 35).map((s) => s.ticker));

    const traces = [];
    const allX = [];
    const allY = [];

    stocks.forEach((s) => {
      const pts = s.tail || [{ x: s.x, y: s.y, quadrant: s.quadrant }];
      const xs = pts.map((p) => p.x);
      const ys = pts.map((p) => p.y);
      allX.push(...xs);
      allY.push(...ys);
      const col = QUAD_COLORS[s.quadrant] || '#94a3b8';

      // Tail polyline (skip tail clutter when >100 stocks unless filtered/few)
      if (stocks.length <= 90 && pts.length >= 2) {
        traces.push({
          type: 'scatter',
          mode: 'lines',
          x: xs,
          y: ys,
          showlegend: false,
          line: { color: col, width: 1.1, shape: 'spline' },
          opacity: 0.48,
          hoverinfo: 'skip',
        });
      }

      const showTxt = labelTickers.has(s.ticker);
      traces.push({
        type: 'scatter',
        mode: showTxt ? 'markers+text' : 'markers',
        x: [s.x],
        y: [s.y],
        text: showTxt ? [s.ticker] : undefined,
        textposition: s.y >= 100 ? 'top center' : 'bottom center',
        textfont: { size: 8.5, color: col, family: 'JetBrains Mono, monospace' },
        customdata: [s.ticker],
        showlegend: false,
        marker: {
          size: s.ma_aligned ? 9 : 7,
          color: col,
          symbol: s.ma_aligned ? 'diamond' : 'circle',
          line: { color: '#0b111e', width: 1 },
          opacity: 0.92,
        },
        hovertemplate: (
          `<b>${s.ticker}</b> · ${s.company}<br>` +
          `${s.quadrant} (D${s.days_in_quad}) · X=${s.x.toFixed(2)} · Y=${s.y.toFixed(2)}<br>` +
          `Price $${s.price} · 30D ${s.ret_30d >= 0 ? '+' : ''}${s.ret_30d}%<br>` +
          `>20d ${s.pct_20}% · >50d ${s.pct_50}% · >200d ${s.pct_200}%<extra></extra>`
        ),
      });
    });

    const maxDev = Math.max(
      4.2,
      ...allX.map((v) => Math.abs(v - 100)),
      ...allY.map((v) => Math.abs(v - 100)),
    ) * 1.12;
    const xRng = [100 - maxDev, 100 + maxDev];
    const yRng = [100 - maxDev, 100 + maxDev];

    const layout = {
      paper_bgcolor: '#060910',
      plot_bgcolor: '#090e1a',
      height: 410,
      margin: { l: 44, r: 16, t: 28, b: 36 },
      title: {
        text: `${constData?.etf || ''} STOCKS IN QUADRANT (${stocks.length}) · ${timeframe.toUpperCase()}`,
        font: { size: 10, color: '#e2e8f0', family: 'JetBrains Mono, monospace' },
        x: 0.02,
      },
      xaxis: {
        title: { text: 'Stock Trend Ratio vs Group Median (Center=100)', font: { size: 9, color: '#94a3b8' } },
        range: xRng, gridcolor: 'rgba(255,255,255,0.06)', zeroline: false,
        tickfont: { size: 8.5, color: '#cbd5e1', family: 'JetBrains Mono, monospace' },
      },
      yaxis: {
        title: { text: 'Stock Momentum (Center=100)', font: { size: 9, color: '#94a3b8' } },
        range: yRng, gridcolor: 'rgba(255,255,255,0.06)', zeroline: false,
        tickfont: { size: 8.5, color: '#cbd5e1', family: 'JetBrains Mono, monospace' },
      },
      shapes: [
        { type: 'rect', x0: 100, x1: xRng[1], y0: 100, y1: yRng[1], fillcolor: 'rgba(16,185,129,0.07)', line: { width: 0 }, layer: 'below' },
        { type: 'rect', x0: xRng[0], x1: 100, y0: 100, y1: yRng[1], fillcolor: 'rgba(56,189,248,0.07)', line: { width: 0 }, layer: 'below' },
        { type: 'rect', x0: xRng[0], x1: 100, y0: yRng[0], y1: 100, fillcolor: 'rgba(239,68,68,0.07)', line: { width: 0 }, layer: 'below' },
        { type: 'rect', x0: 100, x1: xRng[1], y0: yRng[0], y1: 100, fillcolor: 'rgba(251,191,36,0.07)', line: { width: 0 }, layer: 'below' },
        { type: 'line', x0: 100, x1: 100, y0: yRng[0], y1: yRng[1], line: { color: 'rgba(255,255,255,0.28)', width: 1.2, dash: 'dot' } },
        { type: 'line', x0: xRng[0], x1: xRng[1], y0: 100, y1: 100, line: { color: 'rgba(255,255,255,0.28)', width: 1.2, dash: 'dot' } },
      ],
      annotations: [
        { x: xRng[1] - 0.3, y: yRng[1] - 0.3, xanchor: 'right', yanchor: 'top', text: '<b>LEADING</b>', showarrow: false, font: { size: 9.5, color: '#10b981', family: 'JetBrains Mono, monospace' } },
        { x: xRng[0] + 0.3, y: yRng[1] - 0.3, xanchor: 'left', yanchor: 'top', text: '<b>IMPROVING</b>', showarrow: false, font: { size: 9.5, color: '#38bdf8', family: 'JetBrains Mono, monospace' } },
        { x: xRng[0] + 0.3, y: yRng[0] + 0.3, xanchor: 'left', yanchor: 'bottom', text: '<b>LAGGING</b>', showarrow: false, font: { size: 9.5, color: '#ef4444', family: 'JetBrains Mono, monospace' } },
        { x: xRng[1] - 0.3, y: yRng[0] + 0.3, xanchor: 'right', yanchor: 'bottom', text: '<b>WEAKENING</b>', showarrow: false, font: { size: 9.5, color: '#fbbf24', family: 'JetBrains Mono, monospace' } },
      ],
    };

    Plotly.react(el, traces, layout, { responsive: true, displayModeBar: false });
    el.on?.('plotly_click', (evt) => {
      const sym = evt?.points?.[0]?.customdata;
      if (sym && onTickerClick) onTickerClick(sym);
    });

    return () => {
      try { window.Plotly.purge(el); } catch (_) { /* noop */ }
    };
  }, [plotlyReady, subTab, filteredConstStocks, constData, showAllStockLabels, timeframe, onTickerClick]);

  // =========================================================================
  // PLOTLY 1: BREADTH ROTATION GRAPH (Quadrants, Tails, Top/Bot Rings)
  // =========================================================================
  useEffect(() => {
    if (!plotlyReady || !brgPlotRef.current || subTab !== 'brg' || !activeVariant) return undefined;
    const Plotly = window.Plotly;
    const el = brgPlotRef.current;

    const groupsObj = activeVariant.groups || {};
    const names = Object.keys(groupsObj);
    if (!names.length) return undefined;

    const traces = [];
    const allX = [];
    const allY = [];

    names.forEach((gName) => {
      const g = groupsObj[gName];
      const fullTail = g.tail || [];
      const endSlice = Math.min(fullTail.length, activeDateIdx + 1);
      const startSlice = Math.max(0, endSlice - tailLen);
      const pts = fullTail.slice(startSlice, endSlice);
      if (!pts.length) return;

      const xs = pts.map((p) => p.x);
      const ys = pts.map((p) => p.y);
      allX.push(...xs);
      allY.push(...ys);
      const head = pts[pts.length - 1];
      const col = QUAD_COLORS[head.quadrant] || '#94a3b8';
      const isSel = gName === selectedGroup;

      // Tail polyline
      traces.push({
        type: 'scatter',
        mode: 'lines+markers',
        x: xs,
        y: ys,
        name: gName,
        showlegend: false,
        line: { color: col, width: isSel ? 3 : 1.7, shape: 'spline' },
        marker: { color: col, size: xs.map((_, idx) => (idx === xs.length - 1 ? 0 : 4)), opacity: 0.65 },
        hoverinfo: 'skip',
      });

      // Warning halo ring if Top Prob >= 60 or Bot Prob >= 60
      if (g.top_prob >= 60 || g.bot_prob >= 60) {
        traces.push({
          type: 'scatter',
          mode: 'markers',
          x: [head.x],
          y: [head.y],
          showlegend: false,
          marker: {
            size: 20,
            color: 'rgba(0,0,0,0)',
            line: { color: g.bot_prob >= 60 ? '#00E676' : '#ff3366', width: 2 },
          },
          hoverinfo: 'skip',
        });
      }

      // Head marker + label (use concise ETF symbol so 20+ themes never collide)
      traces.push({
        type: 'scatter',
        mode: 'markers+text',
        x: [head.x],
        y: [head.y],
        text: [g.etf || gName],
        textposition: head.y >= 100 ? 'top center' : 'bottom center',
        textfont: { size: isSel ? 11 : 9.5, color: isSel ? '#ffffff' : col, family: 'JetBrains Mono, monospace' },
        customdata: [gName],
        showlegend: false,
        marker: {
          size: isSel ? 13 : 10,
          color: col,
          symbol: isSel ? 'diamond' : 'circle',
          line: { color: '#0b111e', width: 1.5 },
        },
        hovertemplate: (
          `<b>${gName}</b> (${head.quadrant})<br>` +
          `BR-Ratio (X): <b>${head.x.toFixed(2)}</b> · BR-Mom (Y): <b>${head.y.toFixed(2)}</b><br>` +
          `>20d ${g.pct_20}% · >50d ${g.pct_50}% · >200d ${g.pct_200}%<br>` +
          `Top Prob: ${g.top_prob}% · Bot Prob: ${g.bot_prob}%<extra></extra>`
        ),
      });
    });

    const maxDev = Math.max(
      4.2,
      ...allX.map((v) => Math.abs(v - 100)),
      ...allY.map((v) => Math.abs(v - 100)),
    ) * 1.15;
    const xRng = [100 - maxDev, 100 + maxDev];
    const yRng = [100 - maxDev, 100 + maxDev];

    const layout = {
      paper_bgcolor: '#060910',
      plot_bgcolor: '#090e1a',
      height: 455,
      margin: { l: 46, r: 18, t: 30, b: 38 },
      title: {
        text: `BRG · ${timeframe.toUpperCase()} · ${scope.toUpperCase()} · ${normMode.slice(0, 3).toUpperCase()} (${activeDateStr})`,
        font: { size: 10, color: '#e2e8f0', family: 'JetBrains Mono, monospace' },
        x: 0.02,
      },
      xaxis: {
        title: { text: 'BR-Ratio (Breadth Level Health, Center=100)', font: { size: 9.5, color: '#94a3b8' } },
        range: xRng,
        gridcolor: 'rgba(255,255,255,0.06)',
        zeroline: false,
        tickfont: { size: 9, color: '#cbd5e1', family: 'JetBrains Mono, monospace' },
      },
      yaxis: {
        title: { text: 'BR-Momentum (Slope & Spread Accel, Center=100)', font: { size: 9.5, color: '#94a3b8' } },
        range: yRng,
        gridcolor: 'rgba(255,255,255,0.06)',
        zeroline: false,
        tickfont: { size: 9, color: '#cbd5e1', family: 'JetBrains Mono, monospace' },
      },
      shapes: [
        // Shaded quadrants
        { type: 'rect', x0: 100, x1: xRng[1], y0: 100, y1: yRng[1], fillcolor: 'rgba(16,185,129,0.07)', line: { width: 0 }, layer: 'below' },
        { type: 'rect', x0: xRng[0], x1: 100, y0: 100, y1: yRng[1], fillcolor: 'rgba(56,189,248,0.07)', line: { width: 0 }, layer: 'below' },
        { type: 'rect', x0: xRng[0], x1: 100, y0: yRng[0], y1: 100, fillcolor: 'rgba(239,68,68,0.07)', line: { width: 0 }, layer: 'below' },
        { type: 'rect', x0: 100, x1: xRng[1], y0: yRng[0], y1: 100, fillcolor: 'rgba(251,191,36,0.07)', line: { width: 0 }, layer: 'below' },
        // Center crosshairs
        { type: 'line', x0: 100, x1: 100, y0: yRng[0], y1: yRng[1], line: { color: 'rgba(255,255,255,0.28)', width: 1.3, dash: 'dot' } },
        { type: 'line', x0: xRng[0], x1: xRng[1], y0: 100, y1: 100, line: { color: 'rgba(255,255,255,0.28)', width: 1.3, dash: 'dot' } },
      ],
      annotations: [
        { x: xRng[1] - 0.3, y: yRng[1] - 0.3, xanchor: 'right', yanchor: 'top', text: '<b>LEADING</b>', showarrow: false, font: { size: 10, color: '#10b981', family: 'JetBrains Mono, monospace' } },
        { x: xRng[0] + 0.3, y: yRng[1] - 0.3, xanchor: 'left', yanchor: 'top', text: '<b>IMPROVING</b>', showarrow: false, font: { size: 10, color: '#38bdf8', family: 'JetBrains Mono, monospace' } },
        { x: xRng[0] + 0.3, y: yRng[0] + 0.3, xanchor: 'left', yanchor: 'bottom', text: '<b>LAGGING</b>', showarrow: false, font: { size: 10, color: '#ef4444', family: 'JetBrains Mono, monospace' } },
        { x: xRng[1] - 0.3, y: yRng[0] + 0.3, xanchor: 'right', yanchor: 'bottom', text: '<b>WEAKENING</b>', showarrow: false, font: { size: 10, color: '#fbbf24', family: 'JetBrains Mono, monospace' } },
      ],
    };

    Plotly.react(el, traces, layout, { responsive: true, displayModeBar: false });
    el.on?.('plotly_click', (evt) => {
      const cd = evt?.points?.[0]?.customdata;
      if (cd) setSelectedGroup(cd);
    });

    return () => {
      try { window.Plotly.purge(el); } catch (_) { /* noop */ }
    };
  }, [plotlyReady, subTab, activeVariant, selectedGroup, tailLen, activeDateIdx, timeframe, scope, normMode, activeDateStr]);

  // =========================================================================
  // PLOTLY 2: GROUP DRILLDOWN SUBPLOT (Price Index + % > MA20/50/200 + Spread)
  // =========================================================================
  const drillGroupObj = drillSourceVariant?.groups?.[selectedGroup] || activeVariant?.groups?.[selectedGroup] || null;
  const currentRowObj = activeVariant?.groups?.[selectedGroup] || null;

  useEffect(() => {
    if (!plotlyReady || !drillPlotRef.current || subTab !== 'brg' || !drillGroupObj?.drilldown) return undefined;
    const Plotly = window.Plotly;
    const el = drillPlotRef.current;
    const dd = drillGroupObj.drilldown;

    const traces = [
      {
        type: 'scatter',
        mode: 'lines',
        x: dd.dates,
        y: dd.group_index,
        name: 'Group EW Index',
        line: { color: '#e2e8f0', width: 2 },
        xaxis: 'x',
        yaxis: 'y',
      },
      {
        type: 'scatter',
        mode: 'lines',
        x: dd.dates,
        y: dd.pct_20,
        name: '% > 20d MA',
        line: { color: '#38bdf8', width: 1.3 },
        xaxis: 'x2',
        yaxis: 'y2',
      },
      {
        type: 'scatter',
        mode: 'lines',
        x: dd.dates,
        y: dd.pct_50,
        name: '% > 50d MA',
        line: { color: '#10b981', width: 1.8 },
        xaxis: 'x2',
        yaxis: 'y2',
      },
      {
        type: 'scatter',
        mode: 'lines',
        x: dd.dates,
        y: dd.pct_200,
        name: '% > 200d MA',
        line: { color: '#fbbf24', width: 1.6 },
        xaxis: 'x2',
        yaxis: 'y2',
      },
    ];

    const layout = {
      paper_bgcolor: '#060910',
      plot_bgcolor: '#090e1a',
      height: 290,
      margin: { l: 42, r: 16, t: 28, b: 26 },
      title: {
        text: `${selectedGroup} · Price & MA Breadth`,
        font: { size: 9.5, color: '#38bdf8', family: 'JetBrains Mono, monospace' },
        x: 0.02,
      },
      legend: { orientation: 'h', x: 0.01, y: 1.08, font: { size: 8.5, color: '#cbd5e1' } },
      xaxis: { domain: [0, 1], anchor: 'y', showticklabels: false, gridcolor: 'rgba(255,255,255,0.04)' },
      yaxis: { domain: [0.55, 1.0], anchor: 'x', tickfont: { size: 8.5, color: '#cbd5e1' }, gridcolor: 'rgba(255,255,255,0.05)' },
      xaxis2: { domain: [0, 1], anchor: 'y2', matches: 'x', tickfont: { size: 8.5, color: '#94a3b8' }, gridcolor: 'rgba(255,255,255,0.04)' },
      yaxis2: { domain: [0.0, 0.48], anchor: 'x2', range: [0, 102], ticksuffix: '%', tickfont: { size: 8.5, color: '#94a3b8' }, gridcolor: 'rgba(255,255,255,0.05)' },
    };

    Plotly.react(el, traces, layout, { responsive: true, displayModeBar: false });
    return () => {
      try { window.Plotly.purge(el); } catch (_) { /* noop */ }
    };
  }, [plotlyReady, subTab, drillGroupObj, selectedGroup]);

  // =========================================================================
  // PLOTLY 3 & 4: 50Y LOOP ITERATION CHART & HOLDOUT TRADEOFF CURVE
  // =========================================================================
  const proof = payload?.research_proof || null;

  useEffect(() => {
    if (!plotlyReady || subTab !== 'proof' || !proof) return undefined;
    const Plotly = window.Plotly;

    if (iterPlotRef.current && Array.isArray(proof.iteration_log)) {
      const iters = proof.iteration_log.map((r) => `Iter ${r.iter}`);
      Plotly.react(iterPlotRef.current, [
        { type: 'scatter', mode: 'lines+markers', x: iters, y: proof.iteration_log.map((r) => r.dev_score), name: 'Dev Score (1976-09)', line: { color: '#38bdf8', width: 2 } },
        { type: 'scatter', mode: 'lines+markers', x: iters, y: proof.iteration_log.map((r) => r.val_score), name: 'Val Score (2010-18)', line: { color: '#10b981', width: 2 } },
        { type: 'scatter', mode: 'lines+markers', x: iters, y: proof.iteration_log.map((r) => r.val_quad_acc), name: 'Val Quad Acc%', line: { color: '#fbbf24', width: 1.6, dash: 'dot' } },
      ], {
        paper_bgcolor: '#060910', plot_bgcolor: '#090e1a', height: 245,
        margin: { l: 42, r: 16, t: 30, b: 36 },
        title: { text: 'SECTION 11 FEEDBACK LOOP: DEV vs VAL PROGRESSION', font: { size: 9.5, color: '#38bdf8', family: 'JetBrains Mono, monospace' }, x: 0.02 },
        legend: { orientation: 'h', x: 0, y: -0.22, font: { size: 8.5, color: '#cbd5e1' } },
        yaxis: { tickfont: { size: 9, color: '#94a3b8' }, gridcolor: 'rgba(255,255,255,0.06)' },
        xaxis: { tickfont: { size: 9, color: '#cbd5e1' }, gridcolor: 'rgba(255,255,255,0.04)' },
      }, { responsive: true, displayModeBar: false });
    }

    if (tradeoffPlotRef.current && proof.holdout_summary?.bottom?.tradeoff_curve) {
      const tcBot = proof.holdout_summary.bottom.tradeoff_curve.filter((r) => r.precision_pct != null);
      const tcValBot = (proof.val_summary?.bottom?.tradeoff_curve || []).filter((r) => r.precision_pct != null);
      Plotly.react(tradeoffPlotRef.current, [
        {
          type: 'scatter', mode: 'lines+markers+text',
          x: tcBot.map((r) => r.signals), y: tcBot.map((r) => r.precision_pct),
          text: tcBot.map((r) => `${r.threshold}%`), textposition: 'top center',
          textfont: { size: 8.5, color: '#10b981' },
          name: 'Holdout Bot Prec%', line: { color: '#10b981', width: 2 },
        },
        {
          type: 'scatter', mode: 'lines+markers',
          x: tcValBot.map((r) => r.signals), y: tcValBot.map((r) => r.precision_pct),
          name: 'Val Bot Prec%', line: { color: '#38bdf8', width: 1.7, dash: 'dot' },
        },
      ], {
        paper_bgcolor: '#060910', plot_bgcolor: '#090e1a', height: 245,
        margin: { l: 44, r: 16, t: 30, b: 36 },
        title: { text: 'PRECISION vs SIGNAL-FREQUENCY FRONTIER (HOLDOUT)', font: { size: 9.5, color: '#10b981', family: 'JetBrains Mono, monospace' }, x: 0.02 },
        xaxis: { title: { text: 'Raw Threshold Triggers (N)', font: { size: 8.5, color: '#94a3b8' } }, tickfont: { size: 8.5, color: '#94a3b8' }, gridcolor: 'rgba(255,255,255,0.05)' },
        yaxis: { range: [0, 105], ticksuffix: '%', tickfont: { size: 8.5, color: '#94a3b8' }, gridcolor: 'rgba(255,255,255,0.06)' },
        shapes: [{ type: 'line', xref: 'paper', x0: 0, x1: 1, y0: 80, y1: 80, line: { color: 'rgba(251,191,36,0.65)', dash: 'dash', width: 1.2 } }],
        legend: { orientation: 'h', x: 0, y: -0.22, font: { size: 8.5, color: '#cbd5e1' } },
      }, { responsive: true, displayModeBar: false });
    }

    return () => {
      try {
        if (iterPlotRef.current) window.Plotly.purge(iterPlotRef.current);
        if (tradeoffPlotRef.current) window.Plotly.purge(tradeoffPlotRef.current);
      } catch (_) { /* noop */ }
    };
  }, [plotlyReady, subTab, proof]);

  if (loading) {
    return (
      <div className="brg-loading">
        <RefreshCw className="brg-spin" size={28} color="#38bdf8" />
        <span>Loading 50Y CRSP &amp; Live Constituent Breadth Rotation Graph...</span>
      </div>
    );
  }

  if (!payload) {
    return (
      <div className="brg-loading">
        <AlertTriangle size={28} color="#fbbf24" />
        <span>No BRG data found. Click Retry to generate live dataset.</span>
        <button type="button" onClick={handleRefresh} className="brg-btn active">Generate BRG Data</button>
      </div>
    );
  }

  const leadersObj = payload.leaders || { top_20: [], group_leaders: [], qualifying_groups: [] };
  const warningGroups = new Set((leadersObj.qualifying_groups || []).filter((g) => g.top_warning).map((g) => g.group));
  const filteredTop20 = excludeHighTopProb
    ? (leadersObj.top_20 || []).filter((l) => !warningGroups.has(l.group))
    : (leadersObj.top_20 || []);

  const bmSum = activeVariant?.benchmark_summary || {};
  const audit = payload.survivorship_audit || {};
  const ho = proof?.holdout_summary || {};
  const hoBot = ho.bottom || {};
  const hoTop = ho.top || {};
  const hoUc = ho.use_cases || {};
  const uc10 = proof?.uc10_leader_backtest || {};

  return (
    <div className="brg-shell" data-testid="rrg-sma-dashboard">
      {/* COMMAND BAR */}
      <div className="brg-cmdbar">
        <div className="brg-cmd-row">
          <div className="brg-pill-group">
            {[
              { id: 'brg', label: '🎯 BRG & Analogs' },
              { id: 'leaders', label: `🏆 Leader Stocks (${filteredTop20.length})` },
              { id: 'proof', label: '🧪 50Y Loop & Holdout' },
            ].map((t) => (
              <button key={t.id} type="button" onClick={() => setSubTab(t.id)} className={`brg-btn ${subTab === t.id ? 'active cyan' : ''}`}>
                {t.label}
              </button>
            ))}
          </div>

          <div className="brg-cmd-right">
            <span className="brg-date-pill">DATE {payload.trade_date} · {audit.live_parquet?.eligible_latest || 0} US Common</span>
            <a
              href={`/api/rrg_sma/export.csv?variant=${encodeURIComponent(variantKey)}`}
              className="brg-btn"
              title="Export current BRG table & Top 20 Leaders to CSV"
            >
              <Download size={11} /> CSV
            </a>
            <button type="button" onClick={handleRefresh} disabled={refreshing} className="brg-btn active emerald">
              <RefreshCw size={11} className={refreshing ? 'brg-spin' : ''} /> {refreshing ? 'Syncing...' : 'Live Sync'}
            </button>
          </div>
        </div>

        {subTab === 'brg' && (
          <div className="brg-cmd-row secondary">
            <div className="brg-pill-group">
              <span className="brg-lbl">TF</span>
              {['daily', 'weekly'].map((tf) => (
                <button key={tf} type="button" onClick={() => { setTimeframe(tf); setDateIdxOffset(0); }} className={`brg-btn ${timeframe === tf ? 'active' : ''}`}>
                  {tf === 'daily' ? 'Daily' : 'Weekly (Fri)'}
                </button>
              ))}
            </div>

            <div className="brg-pill-group">
              <span className="brg-lbl">UNIVERSE</span>
              {[
                { id: 'sectors', lbl: '11 Sectors' },
                { id: 'themes', lbl: '20 Theme ETFs' },
                { id: 'all_rrg', lbl: 'All 27 RRG' },
                { id: 'sizes', lbl: '4 Size Buckets' },
              ].map((s) => (
                <button key={s.id} type="button" onClick={() => setScope(s.id)} className={`brg-btn ${scope === s.id ? 'active cyan' : ''}`}>
                  {s.lbl}
                </button>
              ))}
            </div>

            <div className="brg-pill-group">
              <span className="brg-lbl">MODE</span>
              {['relative', 'absolute'].map((m) => (
                <button key={m} type="button" onClick={() => setNormMode(m)} className={`brg-btn ${normMode === m ? 'active' : ''}`}>
                  {m === 'relative' ? 'Relative vs Univ' : 'Absolute Self'}
                </button>
              ))}
            </div>

            {timeframe === 'daily' && (
              <div className="brg-pill-group">
                <span className="brg-lbl">WT</span>
                {[{ id: 'ew', lbl: 'Equal-Wt' }, { id: 'capw', lbl: 'Cap-Wt' }].map((w) => (
                  <button key={w.id} type="button" onClick={() => setWeightMode(w.id)} className={`brg-btn ${weightMode === w.id ? 'active' : ''}`}>
                    {w.lbl}
                  </button>
                ))}
              </div>
            )}

            <div className="brg-pill-group">
              <span className="brg-lbl">TAIL</span>
              {[5, 8, 12].map((tl) => (
                <button key={tl} type="button" onClick={() => setTailLen(tl)} className={`brg-btn ${tailLen === tl ? 'active' : ''}`}>
                  {tl}
                </button>
              ))}
            </div>
          </div>
        )}
      </div>

      {/* SURVIVORSHIP & BENCHMARK LINEAGE STRIP */}
      <div className="brg-audit-bar">
        <div className="brg-audit-note">
          <ShieldAlert size={13} color="#fbbf24" />
          <span>{audit.warning}</span>
        </div>
        <div className="brg-bm-chips">
          <span>Benchmark &gt;20d: <strong>{bmSum.pct_20 ?? '—'}%</strong></span>
          <span>&gt;50d: <strong>{bmSum.pct_50 ?? '—'}%</strong></span>
          <span>&gt;200d: <strong>{bmSum.pct_200 ?? '—'}%</strong></span>
          <span>Spread: <strong>{bmSum.breadth_spread ?? '—'}%</strong></span>
        </div>
      </div>

      {/* SUB-VIEW 1: BRG PLOT + DRILLDOWN + ANALOGS + RANKED TABLE */}
      {subTab === 'brg' && (
        <>
          <div className="brg-main-grid">
            <div className="brg-card brg-plot-box">
              <div ref={brgPlotRef} className="brg-plotly-host" />
              {/* DATE SCRUBBER SLIDER */}
              <div className="brg-slider-row">
                <span className="brg-lbl">HISTORY SCRUB ({activeDateStr})</span>
                <input
                  type="range"
                  min={Math.min(5, Math.max(0, tailDates.length - 1))}
                  max={Math.max(0, tailDates.length - 1)}
                  value={activeDateIdx}
                  onChange={(e) => setDateIdxOffset(Math.max(0, tailDates.length - 1 - Number(e.target.value)))}
                  className="brg-range"
                  title="Drag left = earlier session, right = latest"
                />
                <button type="button" onClick={() => setDateIdxOffset(0)} className="brg-btn">Latest</button>
              </div>
            </div>

            {/* PER-GROUP DRILLDOWN & 50Y ANALOG PANEL */}
            <div className="brg-card brg-drill-box">
              {currentRowObj && (
                <div className="brg-drill-head">
                  <div>
                    <strong style={{ color: QUAD_COLORS[currentRowObj.quadrant], fontSize: '13px' }}>{selectedGroup}</strong>
                    <span className="brg-q-badge" style={{ color: QUAD_COLORS[currentRowObj.quadrant], borderColor: QUAD_COLORS[currentRowObj.quadrant] }}>
                      {currentRowObj.quadrant} (D{currentRowObj.days_in_quad})
                    </span>
                  </div>
                  <div className="brg-drill-probs">
                    <span className="brg-prob bot">BOT {currentRowObj.bot_prob}%</span>
                    <span className="brg-prob top">TOP {currentRowObj.top_prob}%</span>
                    <button
                      type="button"
                      onClick={() => constPanelRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' })}
                      className="brg-btn active cyan"
                      title="Jump to all listed constituent stocks in this ETF/group plotted across 4 quadrants"
                    >
                      🔍 Stocks ({constData?.total_stocks ?? currentRowObj.n_eligible})
                    </button>
                  </div>
                </div>
              )}

              <div ref={drillPlotRef} className="brg-plotly-host" />

              {/* k-NN Historical Analogs (50Y CRSP) */}
              <div className="brg-analog-box">
                <div className="brg-analog-title">
                  <span><Target size={12} color="#38bdf8" /> 50Y CRSP k-NN Breadth Analogs ({drillGroupObj?.analogs?.n || payload.market_analog_now?.n || 0} dates)</span>
                </div>
                {(() => {
                  const an = (drillGroupObj?.analogs?.n ? drillGroupObj.analogs : payload.market_analog_now) || {};
                  const sum = an.summary || {};
                  return sum.n ? (
                    <>
                      <div className="brg-analog-stats">
                        <span>1W Med: <strong>{sum.med_1w >= 0 ? '+' : ''}{sum.med_1w}%</strong></span>
                        <span>4W Med: <strong>{sum.med_4w >= 0 ? '+' : ''}{sum.med_4w}%</strong></span>
                        <span>13W Med: <strong style={{ color: sum.med_13w >= 0 ? '#10b981' : '#ef4444' }}>{sum.med_13w >= 0 ? '+' : ''}{sum.med_13w}%</strong></span>
                        <span>26W Med: <strong>{sum.med_26w >= 0 ? '+' : ''}{sum.med_26w}%</strong></span>
                        <span>13W Win: <strong>{sum.win_13w}%</strong></span>
                        <span>Med MaxDD: <strong style={{ color: '#ef4444' }}>{sum.med_max_dd_13w}%</strong></span>
                      </div>
                      <div className="brg-analog-dates">
                        Top Analogs: {(an.analogs || []).slice(0, 5).map((a) => `${a.date} (${a.ret_13w >= 0 ? '+' : ''}${a.ret_13w}%)`).join(' · ')}
                      </div>
                    </>
                  ) : (
                    <span className="brg-muted">Analogs computed for 50Y CRSP Sectors (themes use limited 5Y sample).</span>
                  );
                })()}
              </div>
            </div>
          </div>

          {/* DAILY ALERT STRIP */}
          {Array.isArray(payload.daily_alerts) && payload.daily_alerts.length > 0 && (
            <div className="brg-alerts-strip">
              <span className="brg-lbl">DAILY ROTATION &amp; BREADTH ALERTS:</span>
              {payload.daily_alerts.slice(0, 8).map((al, i) => (
                <button
                  key={`${al.group}-${i}`}
                  type="button"
                  onClick={() => setSelectedGroup(al.group)}
                  className="brg-alert-chip"
                >
                  <strong style={{ color: QUAD_COLORS[al.quadrant] }}>{al.group}</strong>
                  <span>{al.flags.slice(0, 2).join(' · ')}</span>
                  <span style={{ color: '#94a3b8' }}>B{al.bot_prob}/T{al.top_prob}</span>
                </button>
              ))}
            </div>
          )}

          {/* LISTED CONSTITUENT STOCKS IN 4-QUADRANT RRG FOR CLICKED ETF/GROUP */}
          <div className="brg-card brg-const-panel" ref={constPanelRef} data-testid="brg-constituents-panel">
            <div className="brg-const-head">
              <div className="brg-const-title">
                <strong style={{ color: '#38bdf8', fontSize: '12px' }}>
                  {constData?.etf || currentRowObj?.etf || ''} · {selectedGroup}
                </strong>
                <span className="brg-muted">
                  Listed Constituent Stocks in Quadrant ({constLoading ? 'Loading...' : `${filteredConstStocks.length}/${constData?.total_stocks || 0}`}) · Click any stock for Deep Chart
                </span>
              </div>

              <div className="brg-const-controls">
                <div className="brg-pill-group">
                  {[
                    { id: 'ALL', lbl: `All (${constData?.total_stocks || 0})` },
                    { id: 'Leading', lbl: `Lead (${constData?.quadrant_counts?.Leading || 0})` },
                    { id: 'Improving', lbl: `Impr (${constData?.quadrant_counts?.Improving || 0})` },
                    { id: 'Weakening', lbl: `Weak (${constData?.quadrant_counts?.Weakening || 0})` },
                    { id: 'Lagging', lbl: `Lag (${constData?.quadrant_counts?.Lagging || 0})` },
                  ].map((q) => (
                    <button
                      key={q.id}
                      type="button"
                      onClick={() => setConstQuadFilter(q.id)}
                      className={`brg-btn ${constQuadFilter === q.id ? 'active cyan' : ''}`}
                    >
                      {q.lbl}
                    </button>
                  ))}
                </div>
                <input
                  type="text"
                  value={constSearch}
                  onChange={(e) => setConstSearch(e.target.value)}
                  placeholder="Filter ticker..."
                  className="brg-const-search"
                />
                {filteredConstStocks.length > 48 && (
                  <button
                    type="button"
                    onClick={() => setShowAllStockLabels((v) => !v)}
                    className={`brg-btn ${showAllStockLabels ? 'active emerald' : ''}`}
                  >
                    {showAllStockLabels ? 'All Labels ON' : 'All Labels'}
                  </button>
                )}
              </div>
            </div>

            {constLoading ? (
              <div className="brg-loading" style={{ minHeight: 240 }}>
                <RefreshCw className="brg-spin" size={22} color="#38bdf8" />
                <span>Computing MA20/50/200 constituent quadrants for {selectedGroup}...</span>
              </div>
            ) : filteredConstStocks.length === 0 ? (
              <div className="brg-loading" style={{ minHeight: 160 }}>
                <span>No matching eligible constituent stocks for {selectedGroup}.</span>
              </div>
            ) : (
              <div className="brg-const-grid">
                <div className="brg-const-plot-box">
                  <div ref={constPlotRef} className="brg-plotly-host" />
                </div>
                <div className="brg-const-table-wrap">
                  <table className="brg-table">
                    <thead>
                      <tr>
                        <th>Ticker</th>
                        <th>Quad</th>
                        <th>X</th>
                        <th>Y</th>
                        <th>Price</th>
                        <th>%&gt;20/50/200</th>
                        <th>Slope50</th>
                        <th>30D</th>
                        <th>Stack</th>
                      </tr>
                    </thead>
                    <tbody>
                      {filteredConstStocks.map((s) => (
                        <tr key={s.ticker} onClick={() => onTickerClick && onTickerClick(s.ticker)} className="clickable-row">
                          <td title={s.company}><strong style={{ color: '#38bdf8' }}>{s.ticker}</strong></td>
                          <td><span className="brg-q-pill" style={{ color: QUAD_COLORS[s.quadrant], borderColor: `${QUAD_COLORS[s.quadrant]}55` }}>{s.quadrant.slice(0, 4)}</span></td>
                          <td>{s.x.toFixed(1)}</td>
                          <td>{s.y.toFixed(1)}</td>
                          <td>${s.price}</td>
                          <td>{s.pct_20 >= 0 ? '+' : ''}{s.pct_20}/{s.pct_50 >= 0 ? '+' : ''}{s.pct_50}/{s.pct_200 >= 0 ? '+' : ''}{s.pct_200}%</td>
                          <td style={{ color: s.slope_50 >= 0 ? '#10b981' : '#f43f5e' }}>{s.slope_50 >= 0 ? '+' : ''}{s.slope_50}%</td>
                          <td style={{ color: s.ret_30d >= 0 ? '#10b981' : '#f43f5e' }}>{s.ret_30d >= 0 ? '+' : ''}{s.ret_30d}%</td>
                          <td>{s.ma_aligned ? <span style={{ color: '#10b981', fontWeight: 900 }}>✓</span> : '—'}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}
          </div>

          {/* RANKED BREADTH ROTATION TABLE */}
          <div className="brg-card brg-table-wrap">
            <table className="brg-table">
              <thead>
                <tr>
                  <th>Group</th>
                  <th>Quadrant</th>
                  <th>X (BR-Ratio)</th>
                  <th>Y (BR-Mom)</th>
                  <th>Heading</th>
                  <th>Dist</th>
                  <th>Vel</th>
                  <th>Days</th>
                  <th>%&gt;20d</th>
                  <th>%&gt;50d</th>
                  <th>%&gt;200d</th>
                  <th>Spread (20-200)</th>
                  <th>Slope50</th>
                  <th>Top%</th>
                  <th>Bot%</th>
                  <th>Signals / Flags</th>
                </tr>
              </thead>
              <tbody>
                {(activeVariant?.ranked || []).map((r) => (
                  <tr
                    key={r.group}
                    onClick={() => setSelectedGroup(r.group)}
                    className={r.group === selectedGroup ? 'selected' : ''}
                  >
                    <td><strong>{r.group}</strong> <span className="brg-muted">({r.n_eligible})</span></td>
                    <td><span className="brg-q-pill" style={{ color: QUAD_COLORS[r.quadrant], borderColor: `${QUAD_COLORS[r.quadrant]}55` }}>{r.quadrant}</span></td>
                    <td>{r.x.toFixed(2)}</td>
                    <td>{r.y.toFixed(2)}</td>
                    <td>{r.heading}°</td>
                    <td>{r.distance.toFixed(2)}</td>
                    <td>{r.velocity.toFixed(2)}</td>
                    <td>{r.days_in_quad}</td>
                    <td>{r.pct_20}%</td>
                    <td>{r.pct_50}%</td>
                    <td>{r.pct_200}%</td>
                    <td style={{ color: r.breadth_spread >= 0 ? '#10b981' : '#f43f5e' }}>{r.breadth_spread >= 0 ? '+' : ''}{r.breadth_spread}%</td>
                    <td style={{ color: r.med_slope_50 >= 0 ? '#10b981' : '#f43f5e' }}>{r.med_slope_50 >= 0 ? '+' : ''}{r.med_slope_50}%</td>
                    <td style={{ color: r.top_prob >= 60 ? '#ff3366' : '#cbd5e1' }}>{r.top_prob}%</td>
                    <td style={{ color: r.bot_prob >= 60 ? '#00E676' : '#cbd5e1' }}>{r.bot_prob}%</td>
                    <td className="brg-flags-cell">{(r.flags || []).join(', ') || '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}

      {/* SUB-VIEW 2: SECTION 16 LEADER STOCKS FROM LEADING / EMERGING GROUPS */}
      {subTab === 'leaders' && (
        <div className="brg-leaders-wrap">
          <div className="brg-cmdbar" style={{ flexDirection: 'row', justifyContent: 'space-between', flexWrap: 'wrap' }}>
            <div className="brg-pill-group">
              <button type="button" onClick={() => setLeaderView('top20')} className={`brg-btn ${leaderView === 'top20' ? 'active cyan' : ''}`}>
                ⭐ Top 20 Overall Leaders ({filteredTop20.length})
              </button>
              <button type="button" onClick={() => setLeaderView('by_group')} className={`brg-btn ${leaderView === 'by_group' ? 'active cyan' : ''}`}>
                📊 By Leading / Improving Group ({(leadersObj.group_leaders || []).length})
              </button>
            </div>
            <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap', alignItems: 'center' }}>
              <button
                type="button"
                onClick={() => setOnlyPbpeHigh((v) => !v)}
                className={`brg-btn ${onlyPbpeHigh ? 'active emerald' : ''}`}
                title="Filter leader stocks with PBPE breakout probability >= 65%"
              >
                {onlyPbpeHigh ? '🎯 PBPE ≥ 65% ON' : '🎯 Filter PBPE ≥ 65%'}
              </button>
              <button
                type="button"
                onClick={() => scoreLeaderStocksPbpe(leadersObj)}
                disabled={leaderPbpeLoading}
                className="brg-btn"
              >
                <RefreshCw size={11} className={leaderPbpeLoading ? 'brg-spin' : ''} /> {leaderPbpeLoading ? 'Scoring...' : 'Re-Score PBPE'}
              </button>
              <button
                type="button"
                onClick={() => setExcludeHighTopProb((v) => !v)}
                className={`brg-btn ${excludeHighTopProb ? 'active amber' : ''}`}
              >
                {excludeHighTopProb ? 'Excluding Groups TopProb > 70%' : 'Showing All Groups (With TopProb Warnings)'}
              </button>
            </div>
          </div>

          <div className="brg-card brg-table-wrap">
            <table className="brg-table">
              <thead>
                <tr>
                  <th>Ticker</th>
                  <th>Company</th>
                  <th>Group (Quad · X/Y)</th>
                  <th>Score</th>
                  <th>PBPE</th>
                  <th>Rk</th>
                  <th>Price</th>
                  <th>30D Spark</th>
                  <th>%&gt;20/50/200</th>
                  <th>Slope 50/200 (Acc)</th>
                  <th>RS 3/6/12M vs BM</th>
                  <th>52W Hi</th>
                  <th>Ext</th>
                  <th>U/D Vol</th>
                  <th>Cap ($B)</th>
                  <th>Notes</th>
                </tr>
              </thead>
              <tbody>
                {(leaderView === 'top20'
                  ? filteredTop20
                  : (leadersObj.group_leaders || []).flatMap((g) => (excludeHighTopProb && g.top_warning ? [] : g.leaders || []))
                )
                  .filter((l) => {
                    if (!onlyPbpeHigh) return true;
                    const p = leaderPbpeMap[l.ticker];
                    return p && Number(p.total_probability || 0) >= 65;
                  })
                  .map((l, idx) => {
                    const pInfo = leaderPbpeMap[l.ticker];
                    const pProb = pInfo ? Math.round(Number(pInfo.total_probability || 0)) : null;
                    const pReg = pInfo?.regime_classification || '';
                    const pCol = pReg === 'ABSORPTION_SQUEEZE' ? '#10b981' : pReg === 'DISTRIBUTION_TRAP' ? '#f43f5e' : '#f59e0b';
                    const pTag = pReg === 'ABSORPTION_SQUEEZE' ? 'SQZ' : pReg === 'DISTRIBUTION_TRAP' ? 'TRAP' : 'NEU';
                    const pSc = pInfo?.scores || {};
                    const pTip = pInfo
                      ? `PBPE ${pProb}% (${pReg}) | Pivot $${pInfo.pivot_price} | A:${pSc.pillar_a_structural}/30 B:${pSc.pillar_b_microstructure}/35 C:${pSc.pillar_c_options ?? 'N/A'}/20 D:${pSc.pillar_d_trigger}/15`
                      : 'PBPE pending';
                    return (
                  <tr key={`${l.group}-${l.ticker}-${idx}`} onClick={() => onTickerClick && onTickerClick(l.ticker)} className="clickable-row">
                    <td><strong style={{ color: '#38bdf8' }}>{l.ticker}</strong></td>
                    <td className="brg-company-cell" title={l.company}>{l.company}</td>
                    <td>
                      <strong>{l.group}</strong>{' '}
                      <span style={{ color: QUAD_COLORS[l.group_quadrant] || '#94a3b8' }}>
                        ({l.group_quadrant === 'Leading' ? 'Lead' : 'Impr'} {l.group_x}/{l.group_y})
                      </span>
                    </td>
                    <td><span className="brg-score-pill">{l.leader_score}</span></td>
                    <td title={pTip} style={{ fontFamily: 'monospace', whiteSpace: 'nowrap' }}>
                      {pProb !== null ? (
                        <span style={{ color: pCol, fontWeight: 800 }}>
                          {pProb}% <span style={{ fontSize: '0.62rem', opacity: 0.9 }}>{pTag}</span>
                        </span>
                      ) : (
                        <span className="brg-muted">{leaderPbpeLoading ? '...' : '—'}</span>
                      )}
                    </td>
                    <td>#{l.rank_in_group}</td>
                    <td>${l.price}</td>
                    <td><SparklineSvg values={l.sparkline} color={l.rs_3m_bm >= 0 ? '#10b981' : '#38bdf8'} /></td>
                    <td>+{l.pct_above_20} / +{l.pct_above_50} / +{l.pct_above_200}%</td>
                    <td>{l.slope_50}% / {l.slope_200}% ({l.accel_50 >= 0 ? '+' : ''}{l.accel_50})</td>
                    <td style={{ color: l.rs_3m_bm >= 0 ? '#10b981' : '#f43f5e' }}>
                      {l.rs_3m_bm >= 0 ? '+' : ''}{l.rs_3m_bm} / {l.rs_6m_bm >= 0 ? '+' : ''}{l.rs_6m_bm} / {l.rs_12m_bm >= 0 ? '+' : ''}{l.rs_12m_bm}%
                    </td>
                    <td>{l.pct_from_52w_high}%</td>
                    <td><span className={`brg-ext ${String(l.ext_flag).toLowerCase()}`}>{l.ext_flag}</span></td>
                    <td>{l.ud_vol_ratio}x</td>
                    <td>${l.market_cap_b}B</td>
                    <td className="brg-notes-cell" title={l.notes}>{l.notes}</td>
                  </tr>
                    );
                  })}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* SUB-VIEW 3: SECTION 10-13 BACKTEST LOOP, LOCKED HOLDOUT & USE CASES */}
      {subTab === 'proof' && proof && (
        <div className="brg-proof-wrap">
          <div className="brg-kpi-strip">
            <div className="brg-kpi-card">
              <span className="brg-lbl">HOLDOUT BOTTOM PRECISION (2019-26)</span>
              <strong style={{ color: hoBot.precision_pct >= 80 ? '#10b981' : '#fbbf24' }}>
                {hoBot.precision_pct}% ({hoBot.signals} sigs)
              </strong>
              <span>CI {hoBot.ci_95?.[0]}–{hoBot.ci_95?.[1]}% · Lift {hoBot.lift}x · PR-AUC {hoBot.pr_auc}</span>
            </div>
            <div className="brg-kpi-card">
              <span className="brg-lbl">HOLDOUT TOP PRECISION</span>
              <strong style={{ color: hoTop.precision_pct >= 80 ? '#10b981' : '#f87171' }}>
                {hoTop.precision_pct}% ({hoTop.signals} sigs)
              </strong>
              <span>Base Rate {hoTop.base_rate_pct}% · Brier {hoTop.brier} · PR-AUC {hoTop.pr_auc}</span>
            </div>
            <div className="brg-kpi-card">
              <span className="brg-lbl">HOLDOUT QUADRANT ACCURACY</span>
              <strong style={{ color: ho.quadrant_acc_pct >= 80 ? '#10b981' : '#38bdf8' }}>
                {ho.quadrant_acc_pct}% ({hoUc.uc4_sector_quadrant?.calls || 0} calls)
              </strong>
              <span>Target &ge;80%: {ho.quadrant_acc_pct >= 80 ? 'MET' : 'BELOW TARGET (Honest Report)'}</span>
            </div>
            <div className="brg-kpi-card">
              <span className="brg-lbl">USE CASE 10: LEADER SELECTION (2023-26)</span>
              <strong style={{ color: '#10b981' }}>{uc10.leader_precision_vs_group_pct || 0}% Beat Group</strong>
              <span>4W Avg +{uc10.avg_4w_pct}% vs Grp +{uc10.group_4w_pct}% · CAGR {uc10.cagr_pct}% (Sharpe {uc10.sharpe})</span>
            </div>
          </div>

          <div className="brg-proof-charts">
            <div className="brg-card"><div ref={iterPlotRef} className="brg-plotly-host" /></div>
            <div className="brg-card"><div ref={tradeoffPlotRef} className="brg-plotly-host" /></div>
          </div>

          {/* ITERATION LOG & USE CASES */}
          <div className="brg-proof-tables">
            <div className="brg-card brg-table-wrap">
              <div className="brg-subhead">Section 11 Dev (1976-2009) → Val (2010-2018) Iteration Log ({proof.configs_tried} configs tested)</div>
              <table className="brg-table">
                <thead>
                  <tr>
                    <th>Iter</th>
                    <th>Category</th>
                    <th>Dev Score</th>
                    <th>Val Score</th>
                    <th>Val Bot%</th>
                    <th>Val Top%</th>
                    <th>Val Quad%</th>
                    <th>Status</th>
                    <th>Hypothesis</th>
                  </tr>
                </thead>
                <tbody>
                  {(proof.iteration_log || []).map((it) => (
                    <tr key={it.iter}>
                      <td><strong>#{it.iter}</strong></td>
                      <td>{it.category}</td>
                      <td>{it.dev_score}</td>
                      <td>{it.val_score}</td>
                      <td>{it.val_bot_prec}% (n={it.val_bot_sigs})</td>
                      <td>{it.val_top_prec}% (n={it.val_top_sigs})</td>
                      <td>{it.val_quad_acc}%</td>
                      <td><strong style={{ color: it.status === 'REVERTED' ? '#f87171' : '#10b981' }}>{it.status}</strong></td>
                      <td className="brg-notes-cell">{it.hypothesis}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <div className="brg-card brg-table-wrap">
              <div className="brg-subhead">Section 13 Locked Holdout Use Cases (10 bps / 25 bps small-cap tx costs, next-bar execution)</div>
              <table className="brg-table">
                <thead>
                  <tr>
                    <th>Use Case (Holdout 2019-2026)</th>
                    <th>CAGR</th>
                    <th>BM CAGR</th>
                    <th>Sharpe</th>
                    <th>Max DD</th>
                    <th>BM DD</th>
                    <th>Notes</th>
                  </tr>
                </thead>
                <tbody>
                  {[
                    { name: '1A. Market Timing (Long/Flat)', ...hoUc.uc1_market_long_flat, note: 'Risk-on vs TopProb cash filter' },
                    { name: '1B. Market Timing (Long/Short)', ...hoUc.uc1_market_long_short, note: '-0.5x tactical hedge' },
                    { name: '2. Sector Rotation (Top-3 Weekly vs EW)', ...hoUc.uc2_sector_rotation, note: `Turnover ${hoUc.uc2_sector_rotation?.turnover_ann}x/yr` },
                    { name: '3. Sector Long/Short (Lead vs Lag)', ...hoUc.uc3_sector_long_short, note: 'Market-neutral L/S' },
                    { name: '6. Risk Mgmt (TopProb Scaling)', ...hoUc.uc6_risk_management, note: `DD diff ${hoUc.uc6_risk_management?.dd_reduction}%` },
                    { name: '5. Theme Rotation (5Y Limited Hist)', cagr: proof.uc5_theme_rotation?.cagr, bm_cagr: proof.uc5_theme_rotation?.bm_cagr, sharpe: proof.uc5_theme_rotation?.sharpe, max_dd: '—', bm_max_dd: '—', note: proof.uc5_theme_rotation?.period },
                    { name: '10. Leader Stocks vs Benchmark', cagr: uc10.cagr_pct, bm_cagr: uc10.benchmark_cagr_pct, sharpe: uc10.sharpe, max_dd: uc10.max_dd_pct, bm_max_dd: '—', note: `4W Win vs Grp: ${uc10.leader_precision_vs_group_pct}%` },
                  ].map((u) => (
                    <tr key={u.name}>
                      <td><strong>{u.name}</strong></td>
                      <td style={{ color: Number(u.cagr) >= Number(u.bm_cagr || 0) ? '#10b981' : '#cbd5e1' }}>{u.cagr ?? '—'}%</td>
                      <td>{u.bm_cagr ?? '—'}%</td>
                      <td>{u.sharpe ?? '—'}</td>
                      <td style={{ color: '#f87171' }}>{u.max_dd ?? '—'}%</td>
                      <td>{u.bm_max_dd ?? '—'}%</td>
                      <td className="brg-muted">{u.note}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <div className="brg-card brg-table-wrap">
              <div className="brg-subhead">50-Year Performance by Decade, Market Regime &amp; 10 Historical Stress Periods</div>
              <table className="brg-table">
                <thead>
                  <tr>
                    <th>Window / Regime</th>
                    <th>Strat CAGR</th>
                    <th>BM CAGR</th>
                    <th>Strat Sharpe</th>
                    <th>Strat Max DD</th>
                    <th>BM Max DD</th>
                  </tr>
                </thead>
                <tbody>
                  {[
                    ...(proof.regimes_decades?.by_decade || []).map((x) => ({ lbl: `Decade: ${x.decade}`, ...x })),
                    ...(proof.regimes_decades?.by_regime || []).map((x) => ({ lbl: `Regime: ${x.regime}`, ...x })),
                    ...(proof.regimes_decades?.by_stress || []).map((x) => ({ lbl: `Stress: ${x.period}`, ...x })),
                  ].map((r) => (
                    <tr key={r.lbl}>
                      <td><strong>{r.lbl}</strong></td>
                      <td>{r.cagr}%</td>
                      <td>{r.bm_cagr}%</td>
                      <td>{r.sharpe}</td>
                      <td style={{ color: '#f87171' }}>{r.max_dd}%</td>
                      <td>{r.bm_max_dd}%</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
