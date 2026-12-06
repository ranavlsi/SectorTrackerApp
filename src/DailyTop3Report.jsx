import React, { useState, useEffect } from 'react';
import {
  Trophy,
  RefreshCw,
  Copy,
  Check,
  Download,
  BarChart2,
  Landmark,
  ShieldAlert,
  ShieldCheck,
  Layers,
  Target,
  Activity,
  Sparkles,
} from 'lucide-react';
import './DailyTop3Report.css';

export default function DailyTop3Report({ onInspectDeepChart, onInspectWyckoff }) {
  const [report, setReport] = useState(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState(null);
  const [copiedMd, setCopiedMd] = useState(false);

  const loadReport = async (force = false) => {
    if (force) setRefreshing(true);
    else setLoading(true);
    setError(null);
    try {
      const endpoint = force ? '/api/daily_top3/generate' : '/api/daily_top3';
      const opts = force ? { method: 'POST' } : { method: 'GET' };
      const res = await fetch(endpoint, opts);
      if (!res.ok) throw new Error(`HTTP ${res.status}: Failed to load Daily Top 3 Report`);
      const json = await res.json();
      if (json.error) throw new Error(json.error);
      setReport(json);
    } catch (err) {
      setError(err.message || String(err));
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  };

  useEffect(() => {
    loadReport(false);
  }, []);

  const handleCopyMarkdown = async () => {
    if (!report?.markdown_report) return;
    try {
      await navigator.clipboard.writeText(report.markdown_report);
      setCopiedMd(true);
      setTimeout(() => setCopiedMd(false), 2000);
    } catch (_) {}
  };

  if (loading && !report) {
    return (
      <div className="top3-container">
        <div className="top3-loading-box">
          <RefreshCw size={28} className="spin-animation" color="#fbbf24" />
          <div>Synthesizing all 12+ daily scanners into your Top 3 Conviction Report...</div>
        </div>
      </div>
    );
  }

  if (error && !report) {
    return (
      <div className="top3-container">
        <div className="top3-loading-box" style={{ color: '#f87171', borderColor: 'rgba(244,63,94,0.4)' }}>
          <ShieldAlert size={26} />
          <div>Error loading Daily Top 3 Report: {error}</div>
          <button type="button" className="top3-btn-primary" onClick={() => loadReport(true)}>
            Retry Generation
          </button>
        </div>
      </div>
    );
  }

  const macro = report?.macro_posture || {};
  const funnel = report?.scan_funnel || {};
  const picks = report?.picks || [];
  const runnerUps = report?.runner_ups || [];
  const vetoedTraps = report?.vetoed_traps || [];

  return (
    <div className="top3-container" data-testid="daily-top3-root">
      {/* 1. HERO HEADER & MACRO POSTURE */}
      <div className="top3-hero">
        <div className="top3-hero-top">
          <div>
            <div className="top3-kicker-row">
              <span className="top3-kicker-badge">INSTITUTIONAL SYNTHESIS • REPORT</span>
              <span className="top3-meta-ts">
                {report?.report_date || '—'} · Generated {report?.generated_at || '—'} ({report?.generation_sec || 0}s)
              </span>
            </div>
            <h1>
              <Trophy size={26} color="#fbbf24" />
              Daily Top 3 Conviction Stocks &amp; Execution Brief
            </h1>
            <p className="top3-subtitle">
              Filters {funnel.unique_stocks_evaluated || 0} US equities across {funnel.scanners_fused || 12} scanners,
              auto-vetoing Distribution, Buying Climax, Last-Candle Rejections, and Event-Vol Kinks.
            </p>
          </div>

          <div className="top3-actions-row">
            <button
              type="button"
              className="top3-btn-primary"
              data-testid="top3-regenerate-btn"
              disabled={refreshing}
              onClick={() => loadReport(true)}
            >
              <RefreshCw size={14} className={refreshing ? 'spin-animation' : ''} />
              {refreshing ? 'Synthesizing...' : 'Regenerate Top 3'}
            </button>
            <button type="button" className="top3-btn-ghost" onClick={handleCopyMarkdown}>
              {copiedMd ? <Check size={14} color="#34d399" /> : <Copy size={14} />}
              {copiedMd ? 'Copied MD' : 'Copy Markdown'}
            </button>
            <a className="top3-btn-ghost" href="/api/daily_top3/markdown" download="Daily_Top_3_Report.md">
              <Download size={14} />
              Download .md
            </a>
          </div>
        </div>

        {/* MACRO POSTURE STRIP */}
        <div className="top3-macro-strip" data-testid="top3-macro-banner" style={{ borderColor: `${macro.regime_color || '#f59e0b'}55` }}>
          <div className="top3-macro-left">
            <span className="top3-macro-pill" style={{ background: `${macro.regime_color || '#f59e0b'}22`, color: macro.regime_color || '#fbbf24', border: `1px solid ${macro.regime_color || '#f59e0b'}55` }}>
              MACRO HEALTH {macro.score}/100 · {macro.regime_label}
            </span>
            <span className="top3-macro-sizing">
              Recommended Sizing: <strong>{macro.recommended_sizing}</strong>
            </span>
          </div>
          {macro.historical_context && (
            <div className="top3-macro-context">{macro.historical_context}</div>
          )}
        </div>

        {/* MULTI-SCANNER FUNNEL RIBBON */}
        <div className="top3-funnel-ribbon" data-testid="top3-funnel-ribbon">
          <div className="top3-funnel-cell">
            <span>SCANNERS FUSED</span>
            <strong>{funnel.scanners_fused || 0} Engines</strong>
          </div>
          <div className="top3-funnel-cell">
            <span>STOCKS EVALUATED</span>
            <strong>{funnel.unique_stocks_evaluated || 0}</strong>
          </div>
          <div className="top3-funnel-cell">
            <span>MULTI-ENGINE (≥2)</span>
            <strong style={{ color: '#38bdf8' }}>{funnel.multi_engine_candidates || 0}</strong>
          </div>
          <div className="top3-funnel-cell">
            <span>TRAPS VETOED</span>
            <strong style={{ color: '#f43f5e' }}>{funnel.traps_vetoed || 0}</strong>
          </div>
          <div className="top3-funnel-cell highlight">
            <span>FINAL TOP PICKS</span>
            <strong style={{ color: '#fbbf24' }}>🏆 Top {picks.length}</strong>
          </div>
        </div>
      </div>

      {/* 2. TOP 3 CONVICTION DOSSIER CARDS */}
      <div className="top3-picks-list">
        {picks.map((pick) => {
          const tp = pick.trade_plan || {};
          const isUp = (pick.pct_change || 0) >= 0;
          const rankTone = pick.rank === 1 ? '#fbbf24' : pick.rank === 2 ? '#38bdf8' : '#34d399';
          return (
            <div
              key={pick.ticker}
              className={`top3-pick-card rank-${pick.rank}`}
              data-testid="top3-pick-card"
              style={{ borderTopColor: rankTone }}
            >
              {/* PICK HEADER */}
              <div className="top3-pick-hdr">
                <div className="top3-pick-id">
                  <span className="top3-rank-pill" style={{ background: `${rankTone}22`, color: rankTone, border: `1px solid ${rankTone}66` }}>
                    #{pick.rank} {pick.rank === 1 ? 'TOP CONVICTION' : 'HIGH CONVICTION'}
                  </span>
                  <span className="top3-ticker">${pick.ticker}</span>
                  <span className="top3-company">{pick.name}</span>
                  <span className="top3-sector-tag">{pick.sector}</span>
                </div>

                <div className="top3-pick-stats">
                  <div className="top3-spot-box">
                    <strong>${pick.price?.toFixed(2)}</strong>
                    <span style={{ color: isUp ? '#10b981' : '#f43f5e' }}>
                      {isUp ? `+${pick.pct_change}%` : `${pick.pct_change}%`}
                    </span>
                  </div>
                  <div className="top3-score-box" style={{ borderColor: rankTone, color: rankTone }}>
                    <span>{pick.conviction_score}</span>
                    <small>SCORE</small>
                  </div>
                  <div className="top3-stage-chips">
                    <span className="top3-mini-chip cyan">{pick.stage_code}</span>
                    <span className="top3-mini-chip emerald">TT {pick.tt_score}/8</span>
                    <span className="top3-mini-chip gold">{pick.engine_count} Engines</span>
                    {pick.market_cap_b != null && (
                      <span className="top3-mini-chip slate">Cap ${pick.market_cap_b}B</span>
                    )}
                  </div>
                </div>
              </div>

              {/* EXECUTIVE THESIS */}
              <div className="top3-thesis-box">
                <Sparkles size={16} color={rankTone} style={{ flexShrink: 0, marginTop: '2px' }} />
                <div>
                  <strong>Executive Thesis:</strong> {pick.executive_thesis}
                </div>
              </div>

              {/* CONFLUENCE BADGES */}
              <div className="top3-badges-row">
                {(pick.confluence_badges || []).map((b, idx) => (
                  <span key={idx} className={`top3-eng-badge tone-${b.tone || 'cyan'}`} title={b.detail || ''}>
                    <strong>{b.engine}:</strong> {b.label}
                  </span>
                ))}
              </div>

              {/* 5 REASONING PILLARS */}
              <div className="top3-pillars-grid">
                {Object.entries(pick.reasoning_pillars || {}).map(([key, pillar]) => (
                  <div key={key} className="top3-pillar-card">
                    <div className="top3-pillar-title">
                      {key === 'structure_wyckoff' && <Landmark size={13} color="#10b981" />}
                      {key === 'trend_rs_sr' && <Activity size={13} color="#38bdf8" />}
                      {key === 'options_gex_vanna' && <Layers size={13} color="#c084fc" />}
                      {key === 'dna_seasonality' && <Sparkles size={13} color="#fbbf24" />}
                      {key === 'risk_execution' && <Target size={13} color="#fb7185" />}
                      <span>{pillar.title}</span>
                    </div>
                    <ul className="top3-pillar-bullets">
                      {(pillar.bullets || []).map((line, i) => (
                        <li key={i}>{line}</li>
                      ))}
                    </ul>
                  </div>
                ))}
              </div>

              {/* EXECUTION BRACKET & ACTIONS */}
              <div className="top3-plan-footer">
                <div className="top3-bracket-grid">
                  <div className="top3-b-cell">
                    <span>ENTRY</span>
                    <strong style={{ color: '#38bdf8' }}>${tp.entry?.toFixed(2)}</strong>
                  </div>
                  <div className="top3-b-cell">
                    <span>STOP LOSS</span>
                    <strong style={{ color: '#f43f5e' }}>${tp.stop_loss?.toFixed(2)} (-{tp.risk_pct}%)</strong>
                  </div>
                  <div className="top3-b-cell">
                    <span>TARGET 1</span>
                    <strong style={{ color: '#34d399' }}>${tp.target_1?.toFixed(2)}</strong>
                  </div>
                  <div className="top3-b-cell">
                    <span>TARGET 2 (P&amp;F)</span>
                    <strong style={{ color: '#10b981' }}>${tp.target_2?.toFixed(2)} ({tp.rr_ratio}:1 R/R)</strong>
                  </div>
                  <div className="top3-b-cell">
                    <span>TRAIL MA</span>
                    <strong style={{ color: '#22d3ee' }}>{tp.trail_ma}</strong>
                  </div>
                  <div className="top3-b-cell wide">
                    <span>SIZING GUIDANCE</span>
                    <strong style={{ color: '#fde68a' }}>{tp.sizing_guidance}</strong>
                  </div>
                </div>

                <div className="top3-risk-actions-row">
                  <div className="top3-key-risks">
                    <strong>Key Risks &amp; Invalidation:</strong> {(tp.key_risks || []).join(' • ')}
                  </div>
                  <div className="top3-card-cta">
                    {onInspectDeepChart && (
                      <button
                        type="button"
                        className="top3-btn-chart"
                        data-testid="top3-open-chart-btn"
                        onClick={() => onInspectDeepChart(pick.ticker)}
                      >
                        <BarChart2 size={14} />
                        Open in Deep Charting
                      </button>
                    )}
                    {onInspectWyckoff && (
                      <button
                        type="button"
                        className="top3-btn-ghost"
                        onClick={() => onInspectWyckoff()}
                      >
                        <Landmark size={14} />
                        Wyckoff Schematic
                      </button>
                    )}
                  </div>
                </div>
              </div>
            </div>
          );
        })}
      </div>

      {/* 3. RUNNER-UPS (#4-#6) & VETOED TRAPS */}
      <div className="top3-bottom-grid">
        <div className="top3-side-panel" data-testid="top3-runnerups-panel">
          <div className="top3-side-hdr">
            <ShieldCheck size={16} color="#38bdf8" />
            <h3>Runner-Up Watchlist (#4–#6)</h3>
          </div>
          {runnerUps.length === 0 ? (
            <div className="top3-empty-note">No runner-up candidates needed beyond Top 3.</div>
          ) : (
            <div className="top3-sublist">
              {runnerUps.map((ru) => (
                <div key={ru.ticker} className="top3-subrow">
                  <div className="top3-subrow-top">
                    <span className="top3-subrank">#{ru.rank} ${ru.ticker}</span>
                    <span className="top3-subsec">{ru.sector} · {ru.stage_code}</span>
                    <span className="top3-subscore">{ru.conviction_score}/100 ({ru.engine_count} eng)</span>
                  </div>
                  <div className="top3-subrow-desc">
                    {(ru.badges || []).slice(0, 3).map((b) => b.engine).join(' • ')}
                    {onInspectDeepChart && (
                      <button
                        type="button"
                        className="top3-mini-link"
                        onClick={() => onInspectDeepChart(ru.ticker)}
                      >
                        Chart →
                      </button>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="top3-side-panel veto" data-testid="top3-vetoes-panel">
          <div className="top3-side-hdr">
            <ShieldAlert size={16} color="#f43f5e" />
            <h3>Notable Vetoed Traps (Blocked for Protection)</h3>
          </div>
          {vetoedTraps.length === 0 ? (
            <div className="top3-empty-note">No high-confluence trap vetoes triggered today.</div>
          ) : (
            <div className="top3-sublist">
              {vetoedTraps.map((vt) => (
                <div key={vt.ticker} className="top3-subrow veto">
                  <div className="top3-subrow-top">
                    <span className="top3-subrank veto">${vt.ticker}</span>
                    <span className="top3-subsec">{vt.sector} · {vt.engine_count} bullish hits blocked</span>
                    {vt.price != null && <span className="top3-subscore">${Number(vt.price).toFixed(2)}</span>}
                  </div>
                  <div className="top3-veto-reason">{vt.veto_reason}</div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
