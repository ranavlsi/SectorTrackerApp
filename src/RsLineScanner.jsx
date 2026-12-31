import React, { useState, useEffect, useMemo, useRef } from 'react';
import {
  RefreshCw,
  Mail,
  Star,
  AlertCircle,
  ChevronDown,
  ChevronUp,
  Loader,
  BarChart2,
  X,
  Search,
  Zap,
  Target,
  Shield,
  TrendingUp,
  Award,
  Columns,
  Maximize2,
  Filter,
  ArrowUpDown,
  Info,
} from 'lucide-react';
import RsSparkline from './RsSparkline';
import UnifiedPlotlyChart from './UnifiedPlotlyChart';
import TerminalInfoGuide, { RS_LINE_SCANNER_GUIDE_TABS } from './TerminalInfoGuide';

const STRATEGY_PRESETS = [
  { id: 'ALL', label: '🌐 All RS Candidates', desc: 'All stocks passing IBD RS & Base filters' },
  { id: 'SECTOR_THEME_ETFS', label: '🦅 Sector & Theme ETFs', desc: "Bird's-eye RS Line view of all 11 GICS Sector ETFs, 26 Theme ETFs & 5 Benchmarks" },
  { id: 'FLASHING_LIVE', label: '⚡ Flashing Pivots (Live)', desc: 'High-conviction stocks actively approaching or breaking pivot with Volume/VSA/VA/POC confirmation' },
  { id: 'BLUE_DOT_3D', label: '🔵 Blue Dot Pivots (3D)', desc: 'RS Line at 52W High BEFORE Price breakout (Last 3 Sessions)' },
  { id: 'BLUE_DOT_TODAY', label: '⚡ Blue Dot TODAY', desc: 'Fresh RS Line 52W High breakout triggered today' },
  { id: 'CUP_AND_HANDLE', label: '☕ Cup & Handle + RS Lead', desc: 'Confirmed MarketSurge Cup & Handle or Cup base with strong RS' },
  { id: 'MONSTER_90', label: '🏆 RS 90+ Monster Leaders', desc: 'Top 10% IBD Relative Strength Rating (>= 90) & positive Mansfield RS' },
  { id: 'POWER_UPTREND', label: '🔥 Power Uptrends (85+)', desc: 'Trend Strength Meter >= 85 (Full Bullish 21EMA > 50SMA > 200SMA Stack + Rising Slopes)' },
  { id: 'NEAR_BUY_POINT', label: '🎯 Near Buy Point (±5%)', desc: 'Trading within -5% to +3% of Official MarketSurge Buy Point' },
  { id: 'DUAL_BENCHMARK', label: '🚀 Dual SPY & QQQ RS High', desc: 'RS Line >= 98% of 52W High vs BOTH S&P 500 (SPY) and Nasdaq-100 (QQQ)' },
  { id: 'TIGHT_INSTITUTIONAL', label: '🟢 Tight ADR Leaders (≤4%)', desc: 'Low-volatility institutional accumulators (ADR <= 4.0%, RS >= 80)' },
  { id: 'RS_POWER_TREND', label: '🚀 RS Power Trend', desc: 'RS Line in stacked bullish uptrend (RS > 4W > 10W > 40W RS MAs + positive 13W slope)' },
  { id: 'RS_DTL_BREAKOUT', label: '⚡ RS DTL Breakout', desc: 'RS Line breaking out above multi-week Descending Trendline before price breakout' },
  { id: 'RS_TURNAROUND', label: '🌱 RS Turnaround / Coil', desc: 'RS Line reclaiming rising RS-10W MA or coiling tightly above RS-10W support' },
  { id: 'RS_ROLLING_OVER', label: '⚠️ RS Rolling Over', desc: 'RS Line breaking below RS-10W MA with decelerating slope (distribution watch)' },
  { id: 'WATCHLIST', label: '⭐ Saved Watchlist', desc: 'Your starred RS setups saved in local storage' },
];

const TickerCell = ({ item, onClick, onInspectChart, liveAlert, onDrillDownEtf, groupRankInfo }) => {
  const [hoverInfo, setHoverInfo] = useState(null);
  const [healthData, setHealthData] = useState(null);
  const [loading, setLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState(null);

  const handleMouseEnter = (e) => {
    const rect = e.currentTarget.getBoundingClientRect();
    const spaceBelow = window.innerHeight - rect.bottom;
    const renderAbove = spaceBelow < 320;

    setHoverInfo({
      x: rect.left,
      y: renderAbove ? rect.top - 6 : rect.bottom + 6,
      renderAbove,
    });

    if (!healthData && !loading) {
      setLoading(true);
      setErrorMsg(null);
      fetch(`/api/search?ticker=${item.ticker}&t=${new Date().getTime()}`)
        .then((res) => res.json())
        .then((data) => {
          if (data.error) {
            setErrorMsg(data.error);
          } else {
            setHealthData(data);
          }
          setLoading(false);
        })
        .catch((err) => {
          setErrorMsg(err.message || 'Network error');
          setLoading(false);
        });
    }
  };

  const stageColor =
    item.stage_tag === 'Stage 2A Pivot'
      ? '#10b981'
      : item.stage_tag === 'Stage 2 Markup'
      ? '#38bdf8'
      : item.stage_tag === 'Stage 2 Pullback'
      ? '#f59e0b'
      : '#94a3b8';

  const livePxVal = !item.is_etf && liveAlert ? Number(liveAlert.price || liveAlert.current_price || 0) : 0;
  const displayPx = livePxVal > 0 ? livePxVal : Number(item.price || 0);
  const hasLivePx = livePxVal > 0;

  return (
    <td
      className="rs-sticky-col-2"
      style={{ padding: '10px 12px', cursor: 'pointer', zIndex: hoverInfo ? 45 : undefined }}
      onClick={() => onClick && onClick(item.ticker)}
      onMouseEnter={handleMouseEnter}
      onMouseLeave={() => setHoverInfo(null)}
    >
      <div style={{ display: 'flex', flexDirection: 'column', gap: '3px' }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
          <span
            style={{
              color: '#38bdf8',
              fontWeight: 900,
              fontSize: '0.95rem',
              fontFamily: 'monospace',
              letterSpacing: '0.02em',
            }}
          >
            {item.ticker}
          </span>
          <span
            style={{
              color: hasLivePx ? '#6ee7b7' : '#e2e8f0',
              fontFamily: 'monospace',
              fontSize: '0.82rem',
              fontWeight: 700,
            }}
            title={hasLivePx ? 'Live RTH price from Intraday Pivot Radar' : 'Latest EOD close'}
          >
            ${displayPx.toFixed(2)}
          </span>
          {hasLivePx && (
            <span
              title="Live RTH price from Intraday Pivot Radar"
              style={{
                display: 'inline-flex',
                alignItems: 'center',
                gap: '2px',
                fontSize: '0.55rem',
                fontWeight: 900,
                fontFamily: 'monospace',
                color: '#34d399',
                padding: '0 4px',
                borderRadius: '4px',
                background: 'rgba(16, 185, 129, 0.16)',
                border: '1px solid rgba(16, 185, 129, 0.45)',
              }}
            >
              ● LIVE
            </span>
          )}
        </div>
        {item.is_etf && item.etf_label && (
          <div style={{ display: 'flex', alignItems: 'center', gap: '4px', flexWrap: 'nowrap' }}>
            <span
              style={{
                fontSize: '0.62rem',
                fontFamily: 'monospace',
                fontWeight: 800,
                padding: '1px 5px',
                borderRadius: '4px',
                background:
                  item.etf_group === 'SECTOR'
                    ? 'rgba(56, 189, 248, 0.16)'
                    : item.etf_group === 'THEME'
                    ? 'rgba(167, 139, 250, 0.18)'
                    : 'rgba(251, 191, 36, 0.16)',
                border:
                  item.etf_group === 'SECTOR'
                    ? '1px solid rgba(56, 189, 248, 0.45)'
                    : item.etf_group === 'THEME'
                    ? '1px solid rgba(167, 139, 250, 0.48)'
                    : '1px solid rgba(251, 191, 36, 0.45)',
                color:
                  item.etf_group === 'SECTOR'
                    ? '#7dd3fc'
                    : item.etf_group === 'THEME'
                    ? '#ddd6fe'
                    : '#fde68a',
                whiteSpace: 'nowrap',
              }}
            >
              {item.etf_group === 'SECTOR' ? '🏛️' : item.etf_group === 'THEME' ? '🎯' : '📊'} {item.etf_label}
            </span>
            {item.etf_group !== 'INDEX' && onDrillDownEtf && (
              <button
                type="button"
                data-testid="rs-etf-drilldown-btn"
                title={`Drill down to constituent stocks in ${item.etf_label}`}
                onClick={(e) => {
                  e.stopPropagation();
                  onDrillDownEtf(item);
                }}
                style={{
                  fontSize: '0.57rem',
                  fontFamily: 'monospace',
                  fontWeight: 800,
                  padding: '1px 5px',
                  borderRadius: '4px',
                  border: '1px solid rgba(52, 211, 153, 0.45)',
                  background: 'rgba(16, 185, 129, 0.14)',
                  color: '#6ee7b7',
                  cursor: 'pointer',
                  whiteSpace: 'nowrap',
                }}
              >
                → Stocks
              </button>
            )}
          </div>
        )}
        {item.is_etf && (item.lifecycle_label || (item._divState && item._divState !== 'ALIGNED')) && (
          <div style={{ display: 'flex', alignItems: 'center', gap: '3px', flexWrap: 'wrap', fontSize: '0.56rem', fontFamily: 'monospace' }}>
            {item.lifecycle_label && item.lifecycle_stage !== 'BENCHMARK' && (
              <span
                title={item.lifecycle_reason || item.lifecycle_label}
                style={{
                  padding: '0px 4px',
                  borderRadius: '4px',
                  fontWeight: 800,
                  background: `${item.lifecycle_color || '#94a3b8'}22`,
                  border: `1px solid ${item.lifecycle_color || '#94a3b8'}66`,
                  color: item.lifecycle_color || '#cbd5e1',
                  whiteSpace: 'nowrap',
                }}
              >
                {item.lifecycle_label}
              </span>
            )}
            {item._divState && item._divState !== 'ALIGNED' && (
              <span
                title={`Breadth Alpha ${item.breadth_alpha_score} vs Price Alpha ${item.rs_alpha_score} (Spread ${item._divSpread >= 0 ? '+' : ''}${item._divSpread})${item.breadth_div_label ? ` · RRG: ${item.breadth_div_label}` : ''}`}
                style={{
                  padding: '0px 4px',
                  borderRadius: '4px',
                  fontWeight: 800,
                  background: item._divState === 'STEALTH' ? 'rgba(16, 185, 129, 0.16)' : 'rgba(244, 63, 94, 0.16)',
                  border: item._divState === 'STEALTH' ? '1px solid rgba(16, 185, 129, 0.45)' : '1px solid rgba(244, 63, 94, 0.45)',
                  color: item._divState === 'STEALTH' ? '#6ee7b7' : '#fda4af',
                  whiteSpace: 'nowrap',
                }}
              >
                {item._divState === 'STEALTH' ? '🟢 Stealth' : '🔴 Hollow'} {item._divSpread >= 0 ? '+' : ''}{item._divSpread}
              </span>
            )}
          </div>
        )}
        {item.is_etf && item.etf_group !== 'INDEX' && (() => {
          const vel = Number(item.breadth_velocity_5d ?? 0);
          const cs = item.confluence_summary || {};
          const drivers = (item.top_drivers || []).slice(0, 2);
          const showVel = item.breadth_velocity_5d != null;
          const showConf = (cs.opt_flow_count || 0) > 0 || (cs.ict_aplus_count || 0) > 0 || (cs.squeeze_count || 0) > 0;
          if (!showVel && !showConf && !drivers.length) return null;
          return (
            <div style={{ display: 'flex', flexDirection: 'column', gap: '2px', fontSize: '0.56rem', fontFamily: 'monospace' }}>
              {(showVel || showConf) && (
                <div style={{ display: 'flex', alignItems: 'center', gap: '3px', flexWrap: 'wrap' }}>
                  {showVel && (
                    <span
                      title={`5-Day Breadth Delta: Δ20d ${Number(item.breadth_delta_20_5d || 0) >= 0 ? '+' : ''}${Number(item.breadth_delta_20_5d || 0).toFixed(1)}% · Δ50d ${Number(item.breadth_delta_50_5d || 0) >= 0 ? '+' : ''}${Number(item.breadth_delta_50_5d || 0).toFixed(1)}%`}
                      style={{
                        padding: '0 4px',
                        borderRadius: '3px',
                        fontWeight: 800,
                        background: vel >= 0 ? 'rgba(16,185,129,0.14)' : 'rgba(244,63,94,0.14)',
                        color: vel >= 0 ? '#6ee7b7' : '#fda4af',
                        whiteSpace: 'nowrap',
                      }}
                    >
                      5D Δ {vel >= 0 ? '+' : ''}{vel.toFixed(1)}%
                    </span>
                  )}
                  {(cs.opt_flow_count || 0) > 0 && (
                    <span
                      title={`Live Options Flow constituents: ${(cs.confluence_tickers || []).filter((x) => x.tags?.includes('OPT')).map((x) => x.ticker).join(', ')}`}
                      style={{ padding: '0 4px', borderRadius: '3px', background: 'rgba(251,191,36,0.16)', color: '#fde68a', fontWeight: 800, whiteSpace: 'nowrap' }}
                    >
                      ⚡{cs.opt_flow_count} Opt
                    </span>
                  )}
                  {(cs.ict_aplus_count || 0) > 0 && (
                    <span
                      title={`ICT Smart Money A++/A+ constituents: ${(cs.confluence_tickers || []).filter((x) => x.tags?.includes('ICT')).map((x) => x.ticker).join(', ')}`}
                      style={{ padding: '0 4px', borderRadius: '3px', background: 'rgba(56,189,248,0.16)', color: '#7dd3fc', fontWeight: 800, whiteSpace: 'nowrap' }}
                    >
                      🏛️{cs.ict_aplus_count} ICT
                    </span>
                  )}
                  {(cs.squeeze_count || 0) > 0 && (
                    <span
                      title={`Squeeze Radar constituents: ${(cs.confluence_tickers || []).filter((x) => x.tags?.includes('SQZ')).map((x) => x.ticker).join(', ')}`}
                      style={{ padding: '0 4px', borderRadius: '3px', background: 'rgba(249,115,22,0.16)', color: '#fdba74', fontWeight: 800, whiteSpace: 'nowrap' }}
                    >
                      🔥{cs.squeeze_count} Sqz
                    </span>
                  )}
                </div>
              )}
              {drivers.length > 0 && (
                <div style={{ display: 'flex', alignItems: 'center', gap: '3px', color: '#94a3b8', whiteSpace: 'nowrap' }}>
                  <span>Top:</span>
                  {drivers.map((drv, dIdx) => (
                    <React.Fragment key={drv.ticker}>
                      <button
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation();
                          if (onClick) onClick(drv.ticker);
                          else if (onInspectChart) onInspectChart(drv.ticker);
                        }}
                        title={`${drv.ticker} $${Number(drv.price || 0).toFixed(2)} · RS ${drv.rs_rating} · Alpha ${drv.rs_alpha_score}${drv.opt_flow ? ' · ⚡Opt' : ''}${drv.ict_aplus ? ' · 🏛️ICT A+' : ''}${drv.squeeze ? ' · 🔥Sqz' : ''}`}
                        style={{
                          background: 'transparent',
                          border: 'none',
                          padding: 0,
                          color: '#7dd3fc',
                          fontFamily: 'monospace',
                          fontSize: '0.57rem',
                          fontWeight: 800,
                          cursor: 'pointer',
                          textDecoration: 'underline',
                        }}
                      >
                        {drv.ticker}
                      </button>
                      {dIdx < drivers.length - 1 && <span>·</span>}
                    </React.Fragment>
                  ))}
                </div>
              )}
            </div>
          );
        })()}
        {item.is_etf && item._breadthMode && item.breadth_pct_50 != null && (() => {
          const q = item.breadth_quadrant || '';
          const qCol =
            q === 'Leading' ? '#34d399' : q === 'Improving' ? '#38bdf8' : q === 'Weakening' ? '#fbbf24' : q === 'Lagging' ? '#f87171' : '#94a3b8';
          return (
            <div
              title={`RRG_SMA Constituent Breadth (${item.breadth_n_stocks || 0} stocks${item.breadth_proxy_of ? `, proxy: ${item.breadth_proxy_of}` : ''}) · X=${item.breadth_x} Y=${item.breadth_y}${item.breadth_div_label ? ` · ${item.breadth_div_label}` : ''}`}
              style={{ display: 'flex', alignItems: 'center', gap: '4px', flexWrap: 'nowrap', fontSize: '0.58rem', fontFamily: 'monospace' }}
            >
              <span style={{ color: '#cbd5e1', whiteSpace: 'nowrap' }}>
                20d:{Math.round(item.breadth_pct_20)}%·50d:{Math.round(item.breadth_pct_50)}%·200d:{Math.round(item.breadth_pct_200)}%
              </span>
              {q && (
                <span style={{ color: qCol, fontWeight: 800, whiteSpace: 'nowrap' }}>
                  {q}
                </span>
              )}
            </div>
          );
        })()}
        <div style={{ display: 'flex', alignItems: 'center', gap: '4px' }}>
          <span
            style={{
              fontSize: '0.64rem',
              fontFamily: 'monospace',
              fontWeight: 800,
              padding: '1px 5px',
              borderRadius: '4px',
              background: `${stageColor}1f`,
              border: `1px solid ${stageColor}55`,
              color: stageColor,
            }}
          >
            {item.stage_tag || 'Stage 2'}
          </span>
          {item.above_10w && item.above_40w && (
            <span
              style={{
                fontSize: '0.62rem',
                color: '#10b981',
                fontFamily: 'monospace',
              }}
              title="Price above both 10-Week (50d) and 40-Week (200d) SMAs"
            >
              ✓10W/40W
            </span>
          )}
          {liveAlert?.is_flashing && (
            <span
              title={(liveAlert.reasons || []).join(' • ')}
              style={{
                fontSize: '0.62rem',
                fontFamily: 'monospace',
                fontWeight: 900,
                padding: '1px 5px',
                borderRadius: '4px',
                background: liveAlert.state === 'BREAKING_NOW' ? 'rgba(16, 185, 129, 0.22)' : 'rgba(245, 158, 11, 0.22)',
                border: liveAlert.state === 'BREAKING_NOW' ? '1px solid rgba(16, 185, 129, 0.65)' : '1px solid rgba(245, 158, 11, 0.65)',
                color: liveAlert.state === 'BREAKING_NOW' ? '#34d399' : '#fbbf24',
              }}
            >
              {liveAlert.state === 'BREAKING_NOW' ? '🚀' : '⚡'} {liveAlert.pct_above >= 0 ? '+' : ''}{Number(liveAlert.pct_above || 0).toFixed(1)}% · {liveAlert.conviction_score}
            </span>
          )}
        </div>
      </div>

      {hoverInfo && (
        <div
          style={{
            position: 'fixed',
            top: hoverInfo.y,
            left: hoverInfo.x,
            transform: hoverInfo.renderAbove ? 'translateY(-100%)' : 'none',
            width: '300px',
            background: 'rgba(9, 13, 22, 0.98)',
            border: '1px solid rgba(56, 189, 248, 0.5)',
            borderRadius: '10px',
            padding: '0.85rem',
            zIndex: 99999,
            boxShadow: '0 15px 35px rgba(0,0,0,0.75)',
            cursor: 'default',
            pointerEvents: 'none',
            fontFamily: 'monospace',
          }}
        >
          <div
            style={{
              display: 'flex',
              justifyContent: 'space-between',
              alignItems: 'center',
              borderBottom: '1px solid rgba(148,163,184,0.15)',
              paddingBottom: '6px',
              marginBottom: '6px',
            }}
          >
            <strong style={{ color: '#38bdf8', fontSize: '0.92rem' }}>
              {item.ticker} · ${Number(item.price || 0).toFixed(2)}
            </strong>
            <span style={{ color: '#10b981', fontSize: '0.75rem', fontWeight: 800 }}>
              RS {item.rs_rating} · Alpha {item.rs_alpha_score || item.rs_rating}
            </span>
          </div>

          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '6px', marginBottom: '5px', fontSize: '0.67rem', color: '#94a3b8' }}>
            <span style={{ color: groupRankInfo?.sec?.isLeader ? '#34d399' : '#7dd3fc', whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>
              {item.sector || 'Other'}
              {groupRankInfo?.sec ? ` (#${groupRankInfo.sec.rank}/${groupRankInfo.sec.total})` : ''}
            </span>
            {item.theme && (
              <span style={{ color: groupRankInfo?.th?.isLeader ? '#fde68a' : '#c4b5fd', whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>
                {item.theme.split(' · ')[0]}
                {groupRankInfo?.th ? ` (#${groupRankInfo.th.rank}/${groupRankInfo.th.total})` : ''}
              </span>
            )}
          </div>
          {hasLivePx && liveAlert && (
            <div style={{ fontSize: '0.66rem', color: '#6ee7b7', marginBottom: '4px', fontFamily: 'monospace' }}>
              ● LIVE ${displayPx.toFixed(2)} ({liveAlert.pct_above >= 0 ? '+' : ''}{Number(liveAlert.pct_above || 0).toFixed(2)}% vs Pivot)
              {liveAlert.rvol ? ` · ${Number(liveAlert.rvol).toFixed(2)}x RVOL` : ''}
            </div>
          )}

          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '4px', fontSize: '0.73rem', marginBottom: '6px' }}>
            <span style={{ color: '#94a3b8' }}>
              MS Buy Pt: <strong style={{ color: '#10b981' }}>${Number(item.buy_point || 0).toFixed(2)}</strong>
            </span>
            <span style={{ color: '#94a3b8' }}>
              5% Zone: <strong style={{ color: '#34d399' }}>${Number(item.buy_zone_high || 0).toFixed(2)}</strong>
            </span>
            <span style={{ color: '#94a3b8' }}>
              Dist Pivot: <strong style={{ color: '#fbbf24' }}>{item.dist_to_pivot_pct >= 0 ? '+' : ''}{item.dist_to_pivot_pct}%</strong>
            </span>
            <span style={{ color: '#94a3b8' }}>
              -7.5% Stop: <strong style={{ color: '#ef4444' }}>${Number(item.stop_loss || 0).toFixed(2)}</strong>
            </span>
          </div>

          {loading ? (
            <p style={{ margin: 0, fontSize: '0.75rem', color: '#94a3b8' }}>Syncing live technical health...</p>
          ) : healthData && healthData.technicals ? (
            <div style={{ borderTop: '1px solid rgba(148,163,184,0.15)', paddingTop: '6px', fontSize: '0.74rem' }}>
              <p style={{ margin: '0 0 3px 0', color: '#cbd5e1' }}>
                Weinstein Stage:{' '}
                <strong style={{ color: healthData.technicals.stage?.includes('2') ? '#10b981' : '#f59e0b' }}>
                  {healthData.technicals.stage}
                </strong>
              </p>
              <p style={{ margin: '0 0 3px 0', color: '#cbd5e1' }}>
                Momentum:{' '}
                <strong style={{ color: healthData.technicals.momentum_color === 'bullish' ? '#10b981' : '#ef4444' }}>
                  {healthData.technicals.momentum_text}
                </strong>
              </p>
              {healthData.score && (
                <p style={{ margin: 0, color: '#cbd5e1' }}>
                  Master Quant Score: <strong style={{ color: '#38bdf8' }}>{healthData.score}/100</strong>
                </p>
              )}
            </div>
          ) : errorMsg ? (
            <p style={{ margin: 0, fontSize: '0.72rem', color: '#94a3b8' }}>Click ticker to open full report</p>
          ) : null}
        </div>
      )}
    </td>
  );
};

export default function RsLineScanner({ onTickerClick, onOpenDeepChart }) {
  const [data, setData] = useState([]);
  const [sectorThemeEtfs, setSectorThemeEtfs] = useState([]);
  const [etfViewMode, setEtfViewMode] = useState('STOCKS'); // STOCKS | ALL_ETFS | SECTOR | THEME | INDEX
  const [etfRsBasis, setEtfRsBasis] = useState('PRICE'); // PRICE | BREADTH (ONLY applies in ETF Bird's-Eye mode)
  const [etfDivergenceFilter, setEtfDivergenceFilter] = useState('ALL'); // ALL | STEALTH | HOLLOW
  const [etfLifecycleFilter, setEtfLifecycleFilter] = useState('ALL');
  const [showEtfRadar, setShowEtfRadar] = useState(true);
  const [showEtfQuadrantMap, setShowEtfQuadrantMap] = useState(false);
  const [hoverQuadrantEtf, setHoverQuadrantEtf] = useState(null);
  const [telegramStatus, setTelegramStatus] = useState(null); // null | 'sending' | 'sent' | error string
  const [leadingGroupsOnly, setLeadingGroupsOnly] = useState(false);
  const etfHydratedRef = useRef(false);
  const breadthHydratedRef = useRef(false);
  const lifecycleHydratedRef = useRef(false);
  const driversHydratedRef = useRef(false);
  const [loading, setLoading] = useState(false);
  const [lastUpdated, setLastUpdated] = useState(null);
  const [totalScanned, setTotalScanned] = useState(0);
  const [watchlist, setWatchlist] = useState([]);
  const [hoverInfo, setHoverInfo] = useState(null);
  const [liveAlerts, setLiveAlerts] = useState([]);
  const [liveAlertsUpdated, setLiveAlertsUpdated] = useState(null);
  const [liveAlertsSummary, setLiveAlertsSummary] = useState(null);
  const [alertStripFilter, setAlertStripFilter] = useState('ALL'); // ALL | FLASHING | APPROACHING | BREAKING

  // Chart Inspection & Split View State
  const [activeModalTicker, setActiveModalTicker] = useState(null);
  const [modalFullscreen, setModalFullscreen] = useState(false);
  const [splitView, setSplitView] = useState(false);
  const [selectedTicker, setSelectedTicker] = useState('NVDA');

  // Strategy Preset & Filter State
  const [activePreset, setActivePreset] = useState('ALL');
  const [searchQuery, setSearchQuery] = useState('');
  const [minRating, setMinRating] = useState(80);
  const [minTrendScore, setMinTrendScore] = useState(0); // 0, 55, 70, 85 (Trend Strength Meter filter)
  const [rsBadgeFilter, setRsBadgeFilter] = useState('ALL'); // ALL, 12M RS High, 6M RS High, 3M RS High, 1M RS High
  const [patternFilter, setPatternFilter] = useState('ALL'); // ALL, c_and_h, cup, ANY_BASE
  const [stageFilter, setStageFilter] = useState('ALL'); // ALL, Stage 2A Pivot, Stage 2 Markup, Stage 2 Pullback, Stage 1 Basing
  const [blueDotOnly, setBlueDotOnly] = useState(false);
  const [zacksOnly, setZacksOnly] = useState(false);
  const [skipEarnings, setSkipEarnings] = useState(false);
  const [minAdr, setMinAdr] = useState(1);
  const [maxAdr, setMaxAdr] = useState(15);
  const [personalityFilter, setPersonalityFilter] = useState('ALL'); // ALL, TIGHT, IN_BETWEEN, WIDE
  const [minDailyVol, setMinDailyVol] = useState(400000); // 400K+ shares/day (William O'Neil / MarketSurge daily volume constraint)
  const [maxDailyVol, setMaxDailyVol] = useState(0); // 0 = no upper cap, or 5M / 10M cap
  const [minDailyRvol, setMinDailyRvol] = useState(0); // Daily Relative Volume vs 50D avg (e.g. 1.4x = +40% IBD breakout volume)
  const [sectorFilter, setSectorFilter] = useState('ALL');
  const [themeFilter, setThemeFilter] = useState('ALL');
  const [minDollarVol, setMinDollarVol] = useState(2); // $M/day liquidity filter (reliable across all tickers)
  const [minMcap, setMinMcap] = useState(0); // $B (optional since many tickers have mcap=0 in yq cache)
  const [alertEmail, setAlertEmail] = useState('ranavlsi@gmail.com');
  const [showInfoGuide, setShowInfoGuide] = useState(false);

  // Sorting & Pagination State
  const [sortConfig, setSortConfig] = useState({ key: 'rs_alpha_score', direction: 'desc' });
  const [pageSize, setPageSize] = useState(75);
  const [currentPage, setCurrentPage] = useState(1);

  // Sticky Table Scroll Navigation State
  const tableScrollRef = useRef(null);
  const [canScrollLeft, setCanScrollLeft] = useState(false);
  const [canScrollRight, setCanScrollRight] = useState(true);
  const [isScrolledDown, setIsScrolledDown] = useState(false);

  const handleTableScroll = () => {
    const el = tableScrollRef.current;
    if (!el) return;
    setCanScrollLeft(el.scrollLeft > 4);
    setCanScrollRight(el.scrollLeft + el.clientWidth < el.scrollWidth - 4);
    setIsScrolledDown(el.scrollTop > 40);
  };

  const scrollTableHoriz = (delta) => {
    tableScrollRef.current?.scrollBy({ left: delta, behavior: 'smooth' });
  };

  const scrollToColumnKey = (colId) => {
    const el = tableScrollRef.current;
    if (!el) return;
    const th = el.querySelector(`[data-col-group="${colId}"]`);
    if (th) {
      el.scrollTo({ left: Math.max(0, th.offsetLeft - 210), behavior: 'smooth' });
    }
  };

  const scrollTableTop = () => {
    tableScrollRef.current?.scrollTo({ top: 0, behavior: 'smooth' });
  };

  useEffect(() => {
    const saved = localStorage.getItem('rsWatchlist');
    if (saved) {
      try {
        setWatchlist(JSON.parse(saved));
      } catch (e) {}
    }
    fetchData();

    const pollAlerts = async () => {
      try {
        const res = await fetch('/live_market_alerts.json?t=' + new Date().getTime());
        if (res.ok) {
          const json = await res.json();
          setLiveAlerts(json.alerts || []);
          setLiveAlertsUpdated(json.last_updated || null);
          setLiveAlertsSummary(json.summary || null);
        }
      } catch (err) {}
    };
    pollAlerts();
    const interval = setInterval(pollAlerts, 12000);
    return () => clearInterval(interval);
  }, []);

  const fetchData = async () => {
    try {
      const res = await fetch('/rs_scanner_results.json?t=' + new Date().getTime());
      if (res.ok) {
        const json = await res.json();
        const rows = json.results || [];
        setData(rows);
        setSectorThemeEtfs(json.sector_theme_etfs || []);
        setLastUpdated(json.last_updated);
        setTotalScanned(json.total_scanned || rows.length);
        if (rows.length > 0 && !selectedTicker) {
          setSelectedTicker(rows[0].ticker);
        }
      }
    } catch (err) {
      console.error('Failed to load RS data', err);
    }
  };

  // Auto-hydrate sector_theme_etfs (and RRG_SMA breadth fields) on already-open / HMR-reloaded tabs
  useEffect(() => {
    if (data.length > 0 && sectorThemeEtfs.length === 0 && !etfHydratedRef.current) {
      etfHydratedRef.current = true;
      fetchData();
      return;
    }
    if (
      sectorThemeEtfs.length > 0 &&
      sectorThemeEtfs[0]?.breadth_composite == null &&
      !breadthHydratedRef.current
    ) {
      breadthHydratedRef.current = true;
      fetchData();
      return;
    }
    if (
      sectorThemeEtfs.length > 0 &&
      !sectorThemeEtfs[0]?.lifecycle_stage &&
      !lifecycleHydratedRef.current
    ) {
      lifecycleHydratedRef.current = true;
      fetchData();
      return;
    }
    if (
      sectorThemeEtfs.length > 0 &&
      sectorThemeEtfs[0]?.breadth_velocity_5d == null &&
      !driversHydratedRef.current
    ) {
      driversHydratedRef.current = true;
      fetchData();
    }
  }, [data.length, sectorThemeEtfs.length, sectorThemeEtfs[0]?.breadth_composite, sectorThemeEtfs[0]?.lifecycle_stage, sectorThemeEtfs[0]?.breadth_velocity_5d]);

  const sendEtfTelegramBrief = async () => {
    setTelegramStatus('sending');
    try {
      const res = await fetch('/api/rs_etf_rotation_telegram', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ dry_run: false }),
      });
      const json = await res.json();
      if (!res.ok || json.error) {
        setTelegramStatus(json.error || `Error ${res.status}`);
      } else {
        setTelegramStatus('sent');
      }
    } catch (err) {
      setTelegramStatus(err.message || 'Network error');
    }
    setTimeout(() => setTelegramStatus(null), 4000);
  };

  const selectEtfMode = (mode) => {
    setEtfViewMode(mode);
    setEtfDivergenceFilter('ALL');
    setEtfLifecycleFilter('ALL');
    if (mode === 'STOCKS') {
      if (activePreset === 'SECTOR_THEME_ETFS') setActivePreset('ALL');
      return;
    }
    setSectorFilter('ALL');
    setThemeFilter('ALL');
    setStageFilter('ALL');
    setRsBadgeFilter('ALL');
    setPatternFilter('ALL');
    setMinDailyRvol(0);
    if (sectorThemeEtfs.length === 0 || !sectorThemeEtfs[0]?.lifecycle_stage) {
      fetchData();
    }
  };

  const handleDrillDownEtf = (etfItem) => {
    if (!etfItem) return;
    setEtfViewMode('STOCKS');
    setEtfDivergenceFilter('ALL');
    setEtfLifecycleFilter('ALL');
    setActivePreset('ALL');
    setStageFilter('ALL');
    setRsBadgeFilter('ALL');
    setPatternFilter('ALL');
    if (etfItem.etf_group === 'THEME' && etfItem.theme) {
      setThemeFilter(etfItem.theme);
      setSectorFilter('ALL');
    } else if (etfItem.sector) {
      setSectorFilter(etfItem.sector);
      setThemeFilter('ALL');
    }
  };

  const runScanner = async () => {
    setLoading(true);
    try {
      const res = await fetch('/api/run_rs_scanner', { method: 'POST' });
      if (res.ok) {
        let attempts = 0;
        const interval = setInterval(async () => {
          attempts++;
          await fetchData();
          if (attempts >= 24) {
            clearInterval(interval);
            setLoading(false);
          }
        }, 5000);
      } else {
        alert('Failed to start scanner (server returned error).');
        setLoading(false);
      }
    } catch (err) {
      alert('Failed to start scanner: ' + err.message);
      setLoading(false);
    }
  };

  const toggleWatchlist = (item) => {
    const exists = watchlist.find((w) => w.ticker === item.ticker);
    let updated;
    if (exists) {
      updated = watchlist.filter((w) => w.ticker !== item.ticker);
    } else {
      updated = [...watchlist, { ...item, savedAt: new Date().toISOString() }];
    }
    setWatchlist(updated);
    localStorage.setItem('rsWatchlist', JSON.stringify(updated));
  };

  const handleSendAlert = () => {
    if (!alertEmail) {
      alert('Please enter an email address first.');
      return;
    }
    let body = `Institutional RS Line & Blue Dot Scanner Alert\n\n`;
    filteredAndSortedData.slice(0, 25).forEach((item, i) => {
      body += `${i + 1}. ${item.ticker} ($${Number(item.price || 0).toFixed(2)}) — RS Rating: ${item.rs_rating} | Trend Meter: ${
        item.trend_strength_score || item.rs_rating
      }/100 (${item.trend_meter_label || 'Strong'}) | Badge: ${
        item.is_blue_dot ? 'BLUE DOT PIVOT' : item.rs_badge
      } | Buy Pt: $${Number(item.buy_point || 0).toFixed(2)} (${item.dist_to_pivot_pct >= 0 ? '+' : ''}${
        item.dist_to_pivot_pct
      }%)\n`;
    });
    window.location.href = `mailto:${alertEmail}?subject=Top Institutional RS Line Setups&body=${encodeURIComponent(
      body
    )}`;
  };

  // Summary KPIs across entire loaded dataset
  const summaryStats = useMemo(() => {
    let blueDots3d = 0;
    let blueDotsToday = 0;
    let rs90Plus = 0;
    let powerUptrends = 0;
    let strongUptrends = 0;
    let cupAndHandles = 0;
    let cupsForming = 0;
    let dualHighs = 0;
    let nearBuyPt = 0;

    for (let i = 0; i < data.length; i++) {
      const r = data[i];
      if (r.is_blue_dot) blueDots3d++;
      if (r.is_blue_dot_today) blueDotsToday++;
      if (r.rs_rating >= 90) rs90Plus++;
      if ((r.trend_strength_score || 0) >= 85) powerUptrends++;
      else if ((r.trend_strength_score || 0) >= 70) strongUptrends++;
      if (r.pattern_status === 'c_and_h') cupAndHandles++;
      else if (r.pattern_status === 'cup') cupsForming++;
      if ((r.rs_vs_high || 0) >= 98.0 && (r.rs_qqq_vs_high || 0) >= 98.0) dualHighs++;
      if (
        r.dist_to_pivot_pct !== undefined &&
        r.dist_to_pivot_pct >= -5.0 &&
        r.dist_to_pivot_pct <= 3.0 &&
        r.rs_rating >= 80
      ) {
        nearBuyPt++;
      }
    }

    return {
      total: data.length,
      blueDots3d,
      blueDotsToday,
      rs90Plus,
      powerUptrends,
      strongUptrends,
      cupAndHandles,
      cupsForming,
      dualHighs,
      nearBuyPt,
    };
  }, [data]);

  const [showNextDayIdeas, setShowNextDayIdeas] = useState(true);

  const liveAlertMap = useMemo(() => {
    const m = {};
    for (let i = 0; i < liveAlerts.length; i++) {
      const a = liveAlerts[i];
      if (a && a.ticker) m[a.ticker] = a;
    }
    return m;
  }, [liveAlerts]);

  // Rank all 11 Sectors and 26 Themes by max(Price Alpha, Breadth Alpha) for O'Neil Group Strength
  const groupRankMap = useMemo(() => {
    const sectorRank = {};
    const themeRank = {};
    const secs = sectorThemeEtfs
      .filter((r) => r.etf_group === 'SECTOR')
      .map((r) => ({
        ...r,
        _best: Math.max(Number(r.rs_alpha_score || 0), Number(r.breadth_alpha_score || 0)),
      }))
      .sort((a, b) => b._best - a._best);
    secs.forEach((r, idx) => {
      if (r.sector) {
        sectorRank[r.sector] = {
          rank: idx + 1,
          total: secs.length,
          isLeader: idx < 4,
          etf: r.ticker,
          priceAlpha: r.rs_alpha_score,
          breadthAlpha: r.breadth_alpha_score,
        };
      }
    });

    const ths = sectorThemeEtfs
      .filter((r) => r.etf_group === 'THEME' && r.theme)
      .map((r) => ({
        ...r,
        _best: Math.max(Number(r.rs_alpha_score || 0), Number(r.breadth_alpha_score || 0)),
      }))
      .sort((a, b) => b._best - a._best);
    const seenTheme = new Set();
    let tIdx = 0;
    ths.forEach((r) => {
      if (seenTheme.has(r.theme)) return;
      seenTheme.add(r.theme);
      tIdx += 1;
      themeRank[r.theme] = {
        rank: tIdx,
        total: 0,
        isLeader: tIdx <= 7,
        etf: r.ticker,
        priceAlpha: r.rs_alpha_score,
        breadthAlpha: r.breadth_alpha_score,
      };
    });
    Object.values(themeRank).forEach((entry) => {
      entry.total = tIdx;
    });
    return { sectorRank, themeRank };
  }, [sectorThemeEtfs]);

  const isStockInLeadingGroup = (item) => {
    if (!item || item.is_etf) return false;
    if (groupRankMap.sectorRank[item.sector]?.isLeader) return true;
    const tList = Array.isArray(item.themes) ? item.themes : (item.theme ? [item.theme] : []);
    return tList.some((t) => groupRankMap.themeRank[t]?.isLeader);
  };

  // Top 3 Liquid Next-Day Trade Ideas Engine (Dynamic Non-Saturating Conviction Ranking)
  const nextDayPlaybook = useMemo(() => {
    if (!data || data.length === 0) {
      return { ideas: [], usedFallback: false, strictCount: 0 };
    }

    const scoreCandidate = (r, tierTag) => {
      const rs = Number(r.rs_rating || 0);
      const trendScore = Number(r.trend_strength_score || rs);
      const dist = Number(r.dist_to_pivot_pct || 0);
      const rvol = Number(r.daily_rvol || 0);
      const volM = Number(r.avg_daily_vol_50d || 0) / 1e6;
      const dvolM = Number(r.dollar_vol_m || 0);
      const price = Number(r.price || 0);
      const buyPt = Number(r.buy_point || price);
      const roc4w = Number(r.rs_roc_4w || 0);
      const la = liveAlertMap[r.ticker];

      // Calibrated non-saturating scale (~0..96 typical max, preventing 99-ceiling tie pileup)
      const basePts = rs * 0.16 + trendScore * 0.16;
      const patternBonus = r.pattern_status === 'c_and_h' ? 16 : r.pattern_status === 'cup' ? 11 : 0;
      const freshMomentumBonus =
        (r.is_blue_dot_today ? 11 : r.is_blue_dot ? 6 : 0) +
        (r.rs_dtl_breakout ? 7 : 0) +
        Math.max(-6, Math.min(8, roc4w * 1.1)) +
        (r.rs_accel_state === 'ACCELERATING' ? 3 : 0);
      const proximityBonus = Math.max(0, 12 - Math.abs(dist) * 2.4);
      const volQualityBonus =
        dist >= 0
          ? Math.min(10, Math.max(0, (rvol - 0.95) * 10))
          : rvol <= 0.75
            ? 7
            : rvol <= 1.0
              ? 4
              : Math.min(9, (rvol - 0.9) * 8);
      const liveAlertBonus = la?.is_flashing ? 8 : la && (la.state === 'APPROACHING' || la.state === 'AT_PIVOT') ? 4 : 0;
      const groupLeaderBonus = isStockInLeadingGroup(r) ? 4 : 0;

      const rawConviction =
        basePts + patternBonus + freshMomentumBonus + proximityBonus + volQualityBonus + liveAlertBonus + groupLeaderBonus;
      const convictionScore = Math.max(1, Math.min(99, Math.round(rawConviction)));

      const volMode =
        dist < 0 && rvol <= 0.85
          ? 'VDU_COIL'
          : rvol >= 1.1
            ? 'SURGE'
            : 'NORMAL';

      const volLabel =
        volMode === 'VDU_COIL'
          ? `${rvol.toFixed(2)}x VDU Coil`
          : volMode === 'SURGE'
            ? `${rvol.toFixed(2)}x RVOL Surge`
            : `${rvol.toFixed(2)}x RVOL`;

      const buyZoneHigh = buyPt * 1.05;
      const stopLoss = buyPt * 0.925;
      const target20 = buyPt * 1.2;

      const patternName =
        r.pattern_status === 'c_and_h'
          ? 'Cup with Handle'
          : r.pattern_status === 'cup'
            ? 'Cup Base'
            : r.is_blue_dot
              ? 'RS Blue Dot Pivot'
              : 'Stage 2A Pivot Base';

      const freshTag = r.rs_dtl_breakout
        ? ' • ⚡ RS DTL Breakout'
        : r.is_blue_dot_today
          ? ' • 🔵 Blue Dot Today'
          : roc4w >= 1.5
            ? ` • 4W RS ${roc4w >= 0 ? '+' : ''}${roc4w.toFixed(1)}%`
            : '';

      const thesis = `${patternName} (${dist >= 0 ? `+${dist.toFixed(2)}% above` : `${dist.toFixed(2)}% below`} $${buyPt.toFixed(
        2
      )} pivot) • Trend ${trendScore}/99${freshTag} • ${volLabel} on ${volM.toFixed(2)}M sh/d ($${dvolM >= 1000 ? `${(dvolM / 1000).toFixed(2)}B` : `${Math.round(dvolM)}M`}/d).`;

      return {
        ...r,
        tierTag,
        volMode,
        rawConviction,
        convictionScore,
        patternName,
        buyPt,
        buyZoneHigh,
        stopLoss,
        target20,
        volM,
        dvolM,
        thesis,
      };
    };

    // Tier 1: Strict Liquid Institutional Stage-2A Pivot
    const strictCandidates = data.filter((r) => {
      if (r.is_etf) return false;
      const price = Number(r.price || 0);
      const vol50d = Number(r.avg_daily_vol_50d || 0);
      const dvolM = Number(r.dollar_vol_m || 0);
      const rs = Number(r.rs_rating || 0);
      const trendScore = Number(r.trend_strength_score || r.rs_rating || 0);
      const dist = Number(r.dist_to_pivot_pct ?? -99);
      const rvol = Number(r.daily_rvol || 0);
      const adr = Number(r.adr_pct || 0);
      const earnDays = Number(r.earnings_days ?? 999);

      if (price < 10 || earnDays <= 7) return false;
      if (vol50d < 2000000 || dvolM < 50) return false;
      if (rs < 85 || trendScore < 85) return false;
      if (dist < -5.0 || dist > 2.0 || adr > 8.0) return false;
      if (dist >= 0 ? rvol < 1.05 : rvol < 0.2) return false;

      return true;
    });

    const strictScored = strictCandidates
      .map((r) => scoreCandidate(r, 'STRICT'))
      .sort((a, b) => b.rawConviction - a.rawConviction || Number(b.rs_roc_4w || 0) - Number(a.rs_roc_4w || 0) || b.rs_rating - a.rs_rating);

    const picked = strictScored.slice(0, 3);
    const strictCount = picked.length;
    let usedFallback = false;

    // Tier 2 Fallback: Fill remaining slots only if Tier 1 yields < 3 ideas
    if (picked.length < 3) {
      const taken = new Set(picked.map((x) => x.ticker));
      const fallbackCandidates = data.filter((r) => {
        if (r.is_etf || taken.has(r.ticker)) return false;
        const price = Number(r.price || 0);
        const vol50d = Number(r.avg_daily_vol_50d || 0);
        const dvolM = Number(r.dollar_vol_m || 0);
        const rs = Number(r.rs_rating || 0);
        const trendScore = Number(r.trend_strength_score || r.rs_rating || 0);
        const dist = Number(r.dist_to_pivot_pct ?? -99);
        const adr = Number(r.adr_pct || 0);
        const earnDays = Number(r.earnings_days ?? 999);

        if (price < 10 || earnDays <= 7) return false;
        if (vol50d < 1000000 || dvolM < 25) return false;
        if (rs < 80 || trendScore < 75) return false;
        if (dist < -6.0 || dist > 3.0 || adr > 9.5) return false;

        return true;
      });

      const fallbackScored = fallbackCandidates
        .map((r) => scoreCandidate(r, 'EXPANDED'))
        .sort((a, b) => b.rawConviction - a.rawConviction || Number(b.rs_roc_4w || 0) - Number(a.rs_roc_4w || 0) || b.rs_rating - a.rs_rating);

      if (fallbackScored.length > 0) {
        usedFallback = true;
        picked.push(...fallbackScored.slice(0, 3 - picked.length));
      }
    }

    return { ideas: picked, usedFallback, strictCount };
  }, [data, liveAlertMap, groupRankMap]);
  const nextDayIdeas = nextDayPlaybook.ideas;

  const visibleLiveAlerts = useMemo(() => {
    if (alertStripFilter === 'FLASHING') return liveAlerts.filter((a) => a.is_flashing);
    if (alertStripFilter === 'APPROACHING') return liveAlerts.filter((a) => a.state === 'APPROACHING' || a.state === 'AT_PIVOT');
    if (alertStripFilter === 'BREAKING') return liveAlerts.filter((a) => a.state === 'BREAKING_NOW');
    return liveAlerts;
  }, [liveAlerts, alertStripFilter]);

  // Dynamic Sector & Theme dropdown options with counts from loaded dataset
  const sectorOptions = useMemo(() => {
    const counts = {};
    for (let i = 0; i < data.length; i++) {
      const s = data[i].sector || 'Other';
      counts[s] = (counts[s] || 0) + 1;
    }
    return Object.entries(counts).sort((a, b) => {
      if (a[0] === 'Other') return 1;
      if (b[0] === 'Other') return -1;
      return b[1] - a[1];
    });
  }, [data]);

  const themeOptions = useMemo(() => {
    const counts = {};
    for (let i = 0; i < data.length; i++) {
      const r = data[i];
      const tList = Array.isArray(r.themes) ? r.themes : (r.theme ? [r.theme] : []);
      for (let j = 0; j < tList.length; j++) {
        const t = tList[j];
        if (t) counts[t] = (counts[t] || 0) + 1;
      }
    }
    return Object.entries(counts).sort((a, b) => b[1] - a[1]);
  }, [data]);

  const isEtfMode = etfViewMode !== 'STOCKS' || activePreset === 'SECTOR_THEME_ETFS';

  const etfGroupCounts = useMemo(() => {
    const out = { ALL_ETFS: sectorThemeEtfs.length, SECTOR: 0, THEME: 0, INDEX: 0 };
    for (let i = 0; i < sectorThemeEtfs.length; i++) {
      const g = sectorThemeEtfs[i].etf_group;
      if (g in out) out[g]++;
    }
    return out;
  }, [sectorThemeEtfs]);

  const annotateEtfDivergence = (row) => {
    if (!row || !row.is_etf) return row;
    if (row.breadth_alpha_score == null) return { ...row, _divState: 'ALIGNED', _divSpread: 0 };
    const spread = Math.round(Number(row.breadth_alpha_score) - Number(row.rs_alpha_score || 0));
    let divState = 'ALIGNED';
    if (spread >= 18) divState = 'STEALTH';
    else if (spread <= -18) divState = 'HOLLOW';
    return { ...row, _divState: divState, _divSpread: spread };
  };

  const projectEtfForBasis = (row, basis) => {
    const baseRow = annotateEtfDivergence(row);
    if (!baseRow || !baseRow.is_etf || basis !== 'BREADTH') return baseRow;
    if (baseRow.breadth_composite == null) {
      return { ...baseRow, _breadthMode: true };
    }
    const comp = Number(baseRow.breadth_composite);
    const bars = comp >= 70 ? 5 : comp >= 55 ? 4 : comp >= 40 ? 3 : comp >= 25 ? 2 : 1;
    const tLabel =
      comp >= 70 ? 'STRONG BREADTH' : comp >= 55 ? 'EXPANDING' : comp >= 40 ? 'MIXED BREADTH' : comp >= 25 ? 'WEAK BREADTH' : 'WASHOUT';
    const tColor =
      comp >= 70 ? '#00E676' : comp >= 55 ? '#10b981' : comp >= 40 ? '#38bdf8' : comp >= 25 ? '#f59e0b' : '#ef4444';
    return {
      ...row,
      _breadthMode: true,
      rs_alpha_score: row.breadth_alpha_score ?? row.rs_alpha_score,
      rs_rating: row.breadth_rs_rating ?? row.rs_rating,
      trend_strength_score: Math.round(comp),
      trend_meter_bars: bars,
      trend_meter_label: tLabel,
      trend_meter_color: tColor,
      sparkline: Array.isArray(row.breadth_sparkline) && row.breadth_sparkline.length >= 6 ? row.breadth_sparkline : row.sparkline,
      rs_ma10_sparkline:
        Array.isArray(row.breadth_ma10_sparkline) && row.breadth_ma10_sparkline.length >= 6 ? row.breadth_ma10_sparkline : row.rs_ma10_sparkline,
      rs_trend_state: row.breadth_trend_state || row.rs_trend_state,
      rs_trend_label: row.breadth_trend_label || row.rs_trend_label,
      rs_trend_color: row.breadth_trend_color || row.rs_trend_color,
      rs_trend_score: row.breadth_trend_score ?? row.rs_trend_score,
      rs_dtl_breakout: Boolean(row.breadth_dtl_breakout),
      rs_dtl_line: row.breadth_dtl_line ?? row.rs_dtl_line,
      rs_roc_4w: row.breadth_roc_4w ?? row.rs_roc_4w,
      rs_roc_13w: row.breadth_roc_13w ?? row.rs_roc_13w,
      rs_roc_26w: row.breadth_roc_26w ?? row.rs_roc_26w,
      mansfield_rs: Number(((row.breadth_x ?? 100) - 100).toFixed(2)),
      mansfield_slope: Number(((row.breadth_y ?? 100) - 100).toFixed(2)),
    };
  };

  const etfRegimeCounts = useMemo(() => {
    const out = { RS_POWER_TREND: 0, RS_DTL_BREAKOUT: 0, RS_TURNAROUND: 0, RS_ROLLING_OVER: 0, STEALTH: 0, HOLLOW: 0, LAGGING: 0 };
    const base = (
      etfViewMode === 'SECTOR' || etfViewMode === 'THEME' || etfViewMode === 'INDEX'
        ? sectorThemeEtfs.filter((r) => r.etf_group === etfViewMode)
        : sectorThemeEtfs
    ).map((r) => projectEtfForBasis(r, etfRsBasis));
    for (let i = 0; i < base.length; i++) {
      const r = base[i];
      if (r.rs_trend_state === 'RS_POWER_UPTREND' || (r.rs_trend_score || 0) >= 76) out.RS_POWER_TREND++;
      if (r.rs_dtl_breakout) out.RS_DTL_BREAKOUT++;
      if (r.rs_trend_state === 'RS_TURNAROUND' || r.rs_trend_state === 'RS_TIGHT_COIL') out.RS_TURNAROUND++;
      if (r.rs_trend_state === 'RS_ROLLING_OVER') out.RS_ROLLING_OVER++;
      if (r._divState === 'STEALTH') out.STEALTH++;
      if (r._divState === 'HOLLOW') out.HOLLOW++;
      if (r.lifecycle_stage === 'LAGGING_WEAK') out.LAGGING++;
    }
    return out;
  }, [sectorThemeEtfs, etfViewMode, etfRsBasis]);

  const etfLifecycleBuckets = useMemo(() => {
    const buckets = {
      ACCELERATING_LEADER: [],
      EARLY_EMERGING: [],
      NEXT_RALLY_WATCH: [],
      TIRING_LEADER: [],
      LAGGING_WEAK: [],
    };
    const base = (
      etfViewMode === 'SECTOR' || etfViewMode === 'THEME'
        ? sectorThemeEtfs.filter((r) => r.etf_group === etfViewMode)
        : sectorThemeEtfs.filter((r) => r.etf_group !== 'INDEX')
    ).map((r) => annotateEtfDivergence(r));
    base.forEach((r) => {
      const k = r.lifecycle_stage;
      if (k && buckets[k]) buckets[k].push(r);
    });
    buckets.EARLY_EMERGING.sort((a, b) => (b.next_leader_score || 0) - (a.next_leader_score || 0));
    buckets.NEXT_RALLY_WATCH.sort((a, b) => (b.next_leader_score || 0) - (a.next_leader_score || 0));
    buckets.ACCELERATING_LEADER.sort(
      (a, b) => Math.max(b.rs_alpha_score || 0, b.breadth_alpha_score || 0) - Math.max(a.rs_alpha_score || 0, a.breadth_alpha_score || 0)
    );
    buckets.TIRING_LEADER.sort((a, b) => (a.rs_roc_4w || 0) - (b.rs_roc_4w || 0));
    buckets.LAGGING_WEAK.sort((a, b) => (b.next_leader_score || 0) - (a.next_leader_score || 0));
    return buckets;
  }, [sectorThemeEtfs, etfViewMode]);

  // Apply Strategy Preset + User Filters + Sorting
  const filteredAndSortedData = useMemo(() => {
    let sourceList;
    if (isEtfMode) {
      const baseEtfs =
        etfViewMode === 'SECTOR' || etfViewMode === 'THEME' || etfViewMode === 'INDEX'
          ? sectorThemeEtfs.filter((r) => r.etf_group === etfViewMode)
          : sectorThemeEtfs;
      sourceList = baseEtfs.map((r) => projectEtfForBasis(r, etfRsBasis));
    } else {
      sourceList = activePreset === 'WATCHLIST' ? watchlist : data;
    }
    const q = searchQuery.trim().toUpperCase();

    const filtered = sourceList.filter((item) => {
      if (q && !item.ticker.toUpperCase().includes(q) && !(item.etf_label || '').toUpperCase().includes(q)) return false;

      // Preset-specific rules (RS trend presets apply to both Stocks & ETF Bird's-Eye view)
      if (!isEtfMode && activePreset === 'FLASHING_LIVE') {
        const la = liveAlertMap[item.ticker];
        if (!la || !la.is_flashing) return false;
      }
      if (activePreset === 'BLUE_DOT_3D' && !item.is_blue_dot) return false;
      if (activePreset === 'BLUE_DOT_TODAY' && !item.is_blue_dot_today) return false;
      if (!isEtfMode && activePreset === 'CUP_AND_HANDLE' && item.pattern_status !== 'c_and_h' && item.pattern_status !== 'cup')
        return false;
      if (!isEtfMode && activePreset === 'MONSTER_90' && (item.rs_rating < 90 || (item.mansfield_rs || 0) < 0)) return false;
      if (!isEtfMode && activePreset === 'POWER_UPTREND' && (item.trend_strength_score || 0) < 85) return false;
      if (
        !isEtfMode &&
        activePreset === 'NEAR_BUY_POINT' &&
        (item.dist_to_pivot_pct === undefined ||
          item.dist_to_pivot_pct < -5.0 ||
          item.dist_to_pivot_pct > 3.0 ||
          item.rs_rating < 80)
      )
        return false;
      if (
        !isEtfMode &&
        activePreset === 'DUAL_BENCHMARK' &&
        ((item.rs_vs_high || 0) < 98.0 || (item.rs_qqq_vs_high || 0) < 98.0)
      )
        return false;
      if (!isEtfMode && activePreset === 'TIGHT_INSTITUTIONAL' && ((item.adr_pct || 99) > 4.0 || item.rs_rating < 80))
        return false;
      if (
        activePreset === 'RS_POWER_TREND' &&
        item.rs_trend_state !== 'RS_POWER_UPTREND' &&
        (item.rs_trend_score || 0) < 76
      )
        return false;
      if (activePreset === 'RS_DTL_BREAKOUT' && !item.rs_dtl_breakout) return false;
      if (
        activePreset === 'RS_TURNAROUND' &&
        item.rs_trend_state !== 'RS_TURNAROUND' &&
        item.rs_trend_state !== 'RS_TIGHT_COIL'
      )
        return false;
      if (activePreset === 'RS_ROLLING_OVER' && item.rs_trend_state !== 'RS_ROLLING_OVER') return false;

      // Common filters across both modes
      if (rsBadgeFilter !== 'ALL' && item.rs_badge !== rsBadgeFilter) return false;
      if (patternFilter === 'c_and_h' && item.pattern_status !== 'c_and_h') return false;
      if (patternFilter === 'cup' && item.pattern_status !== 'cup') return false;
      if (patternFilter === 'ANY_BASE' && item.pattern_status !== 'c_and_h' && item.pattern_status !== 'cup')
        return false;
      if (stageFilter !== 'ALL' && item.stage_tag !== stageFilter) return false;

      // Sector & Theme Filters
      if (sectorFilter !== 'ALL' && (item.sector || 'Other') !== sectorFilter) return false;
      if (themeFilter !== 'ALL') {
        const tList = Array.isArray(item.themes) ? item.themes : (item.theme ? [item.theme] : []);
        if (!tList.includes(themeFilter)) return false;
      }

      const dRvol = item.daily_rvol ?? item.vol_ratio ?? 1.0;
      if (minDailyRvol > 0 && dRvol < minDailyRvol) return false;

      // Stock-only default floors bypassed in Bird's-Eye ETF Mode so leading & lagging sectors/themes all show
      if (isEtfMode) {
        if (etfDivergenceFilter !== 'ALL' && item._divState !== etfDivergenceFilter) return false;
        if (etfLifecycleFilter !== 'ALL' && item.lifecycle_stage !== etfLifecycleFilter) return false;
      } else {
        if (leadingGroupsOnly && !isStockInLeadingGroup(item)) return false;
        if (activePreset !== 'FLASHING_LIVE' && item.rs_rating < minRating) return false;
        if (minTrendScore > 0 && (item.trend_strength_score || 0) < minTrendScore) return false;
        if (blueDotOnly && !item.is_blue_dot) return false;
        if (zacksOnly && item.zacks_rank > 2) return false;
        if (skipEarnings && item.earnings_days !== 999 && item.earnings_days <= 14) return false;
        if (item.adr_pct < minAdr || item.adr_pct > maxAdr) return false;

        // Daily Trading Volume Constraints (50D Avg Daily Shares & Daily RVOL)
        const avgDailyShares = item.avg_daily_vol_50d ?? Math.round((item.volume_20w_avg || 0) / 5);
        const currDailyShares = item.daily_volume ?? Math.round((item.current_volume || 0) / 5);
        const effectiveVol = Math.max(avgDailyShares, currDailyShares);
        if (activePreset !== 'FLASHING_LIVE' && minDailyVol > 0 && effectiveVol < minDailyVol) return false;
        if (maxDailyVol > 0 && effectiveVol > maxDailyVol) return false;

        if (minDollarVol > 0 && (item.dollar_vol_m || 0) < minDollarVol) return false;
        if (minMcap > 0 && item.market_cap > 0 && item.market_cap / 1e9 < minMcap) return false;

        if (personalityFilter === 'TIGHT' && item.adr_pct > 3.5) return false;
        if (personalityFilter === 'IN_BETWEEN' && (item.adr_pct <= 3.5 || item.adr_pct > 6.0)) return false;
        if (personalityFilter === 'WIDE' && item.adr_pct <= 6.0) return false;
      }

      return true;
    });

    const { key, direction } = sortConfig;
    const dir = direction === 'asc' ? 1 : -1;

    return [...filtered].sort((a, b) => {
      if (!isEtfMode && activePreset === 'FLASHING_LIVE' && key === 'rs_alpha_score') {
        const ca = Number(liveAlertMap[a.ticker]?.conviction_score || 0);
        const cb = Number(liveAlertMap[b.ticker]?.conviction_score || 0);
        if (ca !== cb) return cb - ca;
      }
      if (key === 'ticker') {
        return a.ticker.localeCompare(b.ticker) * dir;
      }
      const valA = Number(a[key] ?? -999999);
      const valB = Number(b[key] ?? -999999);
      if (valA === valB) return (b.rs_rating || 0) - (a.rs_rating || 0);
      return (valA - valB) * dir;
    });
  }, [
    data,
    sectorThemeEtfs,
    etfViewMode,
    etfRsBasis,
    etfDivergenceFilter,
    etfLifecycleFilter,
    leadingGroupsOnly,
    groupRankMap,
    isEtfMode,
    watchlist,
    liveAlertMap,
    activePreset,
    searchQuery,
    minRating,
    minTrendScore,
    rsBadgeFilter,
    patternFilter,
    stageFilter,
    blueDotOnly,
    zacksOnly,
    skipEarnings,
    minAdr,
    maxAdr,
    minDailyVol,
    maxDailyVol,
    minDailyRvol,
    sectorFilter,
    themeFilter,
    minDollarVol,
    minMcap,
    personalityFilter,
    sortConfig,
  ]);

  // Reset pagination when filters change
  useEffect(() => {
    setCurrentPage(1);
  }, [
    activePreset,
    etfViewMode,
    etfDivergenceFilter,
    etfLifecycleFilter,
    leadingGroupsOnly,
    searchQuery,
    minRating,
    minTrendScore,
    rsBadgeFilter,
    patternFilter,
    stageFilter,
    blueDotOnly,
    zacksOnly,
    skipEarnings,
    minAdr,
    maxAdr,
    minDailyVol,
    maxDailyVol,
    minDailyRvol,
    sectorFilter,
    themeFilter,
    minDollarVol,
    minMcap,
    personalityFilter,
  ]);

  const totalPages = Math.max(1, Math.ceil(filteredAndSortedData.length / pageSize));
  const paginatedData = useMemo(() => {
    const start = (currentPage - 1) * pageSize;
    return filteredAndSortedData.slice(start, start + pageSize);
  }, [filteredAndSortedData, currentPage, pageSize]);

  const handleSort = (key) => {
    setSortConfig((prev) => ({
      key,
      direction: prev.key === key && prev.direction === 'desc' ? 'asc' : 'desc',
    }));
  };

  const resetAllFilters = () => {
    setActivePreset('ALL');
    setEtfViewMode('STOCKS');
    setEtfRsBasis('PRICE');
    setEtfDivergenceFilter('ALL');
    setEtfLifecycleFilter('ALL');
    setLeadingGroupsOnly(false);
    setSearchQuery('');
    setMinRating(70);
    setMinTrendScore(0);
    setRsBadgeFilter('ALL');
    setPatternFilter('ALL');
    setStageFilter('ALL');
    setBlueDotOnly(false);
    setZacksOnly(false);
    setSkipEarnings(false);
    setMinAdr(1);
    setMaxAdr(15);
    setPersonalityFilter('ALL');
    setMinDailyVol(0);
    setMaxDailyVol(0);
    setMinDailyRvol(0);
    setSectorFilter('ALL');
    setThemeFilter('ALL');
    setMinDollarVol(0);
    setMinMcap(0);
    setSortConfig({ key: 'rs_alpha_score', direction: 'desc' });
  };

  const formatShares = (shares) => {
    const n = Number(shares || 0);
    if (n <= 0) return '—';
    if (n >= 1e6) return `${(n / 1e6).toFixed(2)}M`;
    if (n >= 1e3) return `${(n / 1e3).toFixed(0)}K`;
    return `${n}`;
  };

  const formatMcap = (val, dollarVolM) => {
    if (val && val > 0) {
      const b = val / 1e9;
      if (b >= 1000) return `$${(b / 1000).toFixed(1)}T`;
      return `$${b.toFixed(1)}B`;
    }
    if (dollarVolM && dollarVolM > 0) {
      return `$${dollarVolM.toFixed(1)}M/d`;
    }
    return 'N/A';
  };

  const SortHeader = ({ label, sortKey, align = 'left', title, className = '', dataColGroup }) => {
    const isSorted = sortConfig.key === sortKey;
    return (
      <th
        data-col-group={dataColGroup}
        className={`${isSorted ? 'rs-th-sorted' : ''} ${className}`.trim()}
        onClick={() => handleSort(sortKey)}
        title={title || `Sort by ${label}`}
        style={{
          padding: '10px 10px',
          textAlign: align,
          cursor: 'pointer',
          userSelect: 'none',
          whiteSpace: 'nowrap',
          color: isSorted ? '#38bdf8' : '#94a3b8',
          fontSize: '0.72rem',
          fontFamily: 'monospace',
          textTransform: 'uppercase',
          letterSpacing: '0.04em',
        }}
      >
        <span style={{ display: 'inline-flex', alignItems: 'center', gap: '4px' }}>
          {label}
          {isSorted ? (
            sortConfig.direction === 'desc' ? (
              <ChevronDown size={13} color="#38bdf8" />
            ) : (
              <ChevronUp size={13} color="#38bdf8" />
            )
          ) : (
            <ArrowUpDown size={11} color="#475569" />
          )}
        </span>
      </th>
    );
  };

  useEffect(() => {
    handleTableScroll();
    window.addEventListener('resize', handleTableScroll);
    return () => window.removeEventListener('resize', handleTableScroll);
  }, [paginatedData, splitView, pageSize]);

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem', color: '#f8fafc' }}>
      <style>{`
        @keyframes rsFlashBreakout {
          0%, 100% { border-color: rgba(16, 185, 129, 0.45); box-shadow: 0 0 10px rgba(16, 185, 129, 0.16); }
          50% { border-color: rgba(52, 211, 153, 0.98); box-shadow: 0 0 22px rgba(16, 185, 129, 0.42); }
        }
        @keyframes rsFlashApproaching {
          0%, 100% { border-color: rgba(245, 158, 11, 0.45); box-shadow: 0 0 10px rgba(245, 158, 11, 0.14); }
          50% { border-color: rgba(251, 191, 36, 0.96); box-shadow: 0 0 20px rgba(245, 158, 11, 0.38); }
        }
        @keyframes rsRowPulseBreakout {
          0%, 100% { background-color: rgba(16, 185, 129, 0.05); }
          50% { background-color: rgba(16, 185, 129, 0.13); }
        }
        @keyframes rsRowPulseApproaching {
          0%, 100% { background-color: rgba(245, 158, 11, 0.04); }
          50% { background-color: rgba(245, 158, 11, 0.11); }
        }
        .rs-card-flash-breakout {
          border: 1.5px solid rgba(52, 211, 153, 0.85) !important;
          animation: rsFlashBreakout 1.8s infinite ease-in-out;
        }
        .rs-card-flash-approaching {
          border: 1.5px solid rgba(251, 191, 36, 0.8) !important;
          animation: rsFlashApproaching 2.1s infinite ease-in-out;
        }
        .rs-row-flash-breakout {
          animation: rsRowPulseBreakout 2s infinite ease-in-out;
          box-shadow: inset 3px 0 0 #10b981;
        }
        .rs-row-flash-approaching {
          animation: rsRowPulseApproaching 2.2s infinite ease-in-out;
          box-shadow: inset 3px 0 0 #f59e0b;
        }
        .rs-table-scroll {
          overflow: auto;
          position: relative;
          scrollbar-width: thin;
          scrollbar-color: rgba(56, 189, 248, 0.45) #0b1120;
        }
        .rs-table-scroll::-webkit-scrollbar {
          width: 10px;
          height: 10px;
        }
        .rs-table-scroll::-webkit-scrollbar-track {
          background: #0b1120;
        }
        .rs-table-scroll::-webkit-scrollbar-thumb {
          background: rgba(56, 189, 248, 0.45);
          border-radius: 5px;
          border: 2px solid #0b1120;
        }
        .rs-table-scroll::-webkit-scrollbar-thumb:hover {
          background: #38bdf8;
        }
        .rs-table-scroll::-webkit-scrollbar-corner {
          background: #0b1120;
        }
        .rs-table {
          width: 100%;
          border-collapse: separate;
          border-spacing: 0;
          text-align: left;
        }
        .rs-table thead th {
          position: sticky;
          top: 0;
          z-index: 20;
          background: #0f172a;
          border-bottom: 1px solid rgba(56, 189, 248, 0.28);
          box-shadow: 0 2px 6px rgba(2, 6, 23, 0.45);
        }
        .rs-table thead th.rs-th-sorted {
          background: #13253e;
          border-bottom: 2px solid #38bdf8;
        }
        .rs-sticky-col-1 {
          position: sticky;
          left: 0;
          width: 36px;
          min-width: 36px;
          max-width: 36px;
          z-index: 12;
          background: #0b1120;
        }
        .rs-table thead th.rs-sticky-col-1 {
          z-index: 30;
          background: #0f172a;
        }
        .rs-sticky-col-2 {
          position: sticky;
          left: 36px;
          min-width: 168px;
          z-index: 12;
          background: #0b1120;
          border-right: 1px solid rgba(56, 189, 248, 0.28);
          box-shadow: 6px 0 12px -4px rgba(2, 6, 23, 0.75);
        }
        .rs-table thead th.rs-sticky-col-2 {
          z-index: 30;
          background: #0f172a;
        }
        .rs-table thead th.rs-th-sorted.rs-sticky-col-2 {
          background: #13253e;
        }
        .rs-table tbody tr td {
          border-bottom: 1px solid rgba(148, 163, 184, 0.08);
          transition: background-color 0.12s;
        }
        .rs-table tbody tr:hover td {
          background-color: #132036;
        }
        .rs-table tbody tr.rs-row-selected td {
          background-color: #142a46;
        }
        .rs-table tbody tr.rs-row-flash-breakout td.rs-sticky-col-1,
        .rs-table tbody tr.rs-row-flash-breakout td.rs-sticky-col-2 {
          background-color: #0b1f1c;
        }
        .rs-table tbody tr.rs-row-flash-approaching td.rs-sticky-col-1,
        .rs-table tbody tr.rs-row-flash-approaching td.rs-sticky-col-2 {
          background-color: #1f1a0d;
        }
        .rs-table tbody tr.rs-row-flash-breakout:hover td.rs-sticky-col-1,
        .rs-table tbody tr.rs-row-flash-breakout:hover td.rs-sticky-col-2 {
          background-color: #112e29;
        }
        .rs-table tbody tr.rs-row-flash-approaching:hover td.rs-sticky-col-1,
        .rs-table tbody tr.rs-row-flash-approaching:hover td.rs-sticky-col-2 {
          background-color: #2b2412;
        }
        .rs-nav-btn {
          padding: 2px 8px;
          border-radius: 4px;
          border: 1px solid rgba(148, 163, 184, 0.25);
          background: rgba(15, 23, 42, 0.9);
          color: #cbd5e1;
          font-family: monospace;
          font-size: 0.68rem;
          font-weight: 700;
          cursor: pointer;
          white-space: nowrap;
        }
        .rs-nav-btn:hover:not(:disabled) {
          border-color: rgba(56, 189, 248, 0.65);
          color: #38bdf8;
          background: rgba(56, 189, 248, 0.12);
        }
        .rs-nav-btn:disabled {
          color: #475569;
          cursor: not-allowed;
          opacity: 0.65;
        }
      `}</style>
      {/* ===================================================================== */}
      {/* 1. INSTITUTIONAL COMMAND HEADER & KPI TELEMETRY RIBBON                */}
      {/* ===================================================================== */}
      <div
        style={{
          background: 'linear-gradient(135deg, rgba(15, 23, 42, 0.96), rgba(9, 13, 22, 0.98))',
          border: '1px solid rgba(56, 189, 248, 0.25)',
          borderRadius: '12px',
          padding: '1rem 1.25rem',
          display: 'flex',
          flexDirection: 'column',
          gap: '0.9rem',
        }}
      >
        {/* Top Row: Title, Live Scan Status, Split View Toggle & Actions */}
        <div
          style={{
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'center',
            flexWrap: 'wrap',
            gap: '0.75rem',
          }}
        >
          <div style={{ display: 'flex', flexDirection: 'column', gap: '3px' }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: '10px', flexWrap: 'wrap' }}>
              <h2
                style={{
                  margin: 0,
                  fontSize: '1.35rem',
                  fontWeight: 900,
                  background: 'linear-gradient(90deg, #38bdf8, #00E676)',
                  WebkitBackgroundClip: 'text',
                  WebkitTextFillColor: 'transparent',
                  display: 'flex',
                  alignItems: 'center',
                  gap: '8px',
                }}
              >
                <Award size={22} color="#00E676" />
                IBD &amp; MarketSurge Relative Strength (RS) Line Scanner
              </h2>
              <span
                style={{
                  padding: '2px 8px',
                  borderRadius: '5px',
                  background: 'rgba(0, 230, 118, 0.14)',
                  border: '1px solid rgba(0, 230, 118, 0.4)',
                  color: '#00E676',
                  fontFamily: 'monospace',
                  fontSize: '0.72rem',
                  fontWeight: 800,
                }}
              >
                BLUE DOT + MANSFIELD + MARKET-SURGE PIVOTS
              </span>
            </div>
            <div style={{ display: 'flex', alignItems: 'center', gap: '12px', fontSize: '0.76rem', color: '#94a3b8', fontFamily: 'monospace' }}>
              <span>
                Universe Scanned: <strong style={{ color: '#e2e8f0' }}>{totalScanned.toLocaleString()}</strong> stocks
              </span>
              <span>·</span>
              <span>
                Matching Filter: <strong style={{ color: '#38bdf8' }}>{filteredAndSortedData.length.toLocaleString()}</strong> setups
              </span>
              {lastUpdated && (
                <>
                  <span>·</span>
                  <span style={{ color: '#10b981' }}>
                    Last Scan: {new Date(lastUpdated).toLocaleString()}
                  </span>
                </>
              )}
            </div>
          </div>

          {/* Right Action Controls */}
          <div style={{ display: 'flex', alignItems: 'center', gap: '8px', flexWrap: 'wrap' }}>
            <button
              type="button"
              onClick={() => setSplitView((s) => !s)}
              style={{
                padding: '6px 12px',
                borderRadius: '7px',
                border: splitView ? '1px solid #38bdf8' : '1px solid rgba(148,163,184,0.28)',
                background: splitView ? 'rgba(56, 189, 248, 0.22)' : 'rgba(15, 23, 42, 0.8)',
                color: splitView ? '#38bdf8' : '#cbd5e1',
                fontFamily: 'monospace',
                fontSize: '0.76rem',
                fontWeight: 800,
                cursor: 'pointer',
                display: 'flex',
                alignItems: 'center',
                gap: '6px',
              }}
              title="Toggle Split-Screen Interactive RS & MarketSurge Chart Dock alongside the Scanner Table"
            >
              <Columns size={15} />
              {splitView ? 'Hide Split Chart Dock' : 'Split Table + Live Chart'}
            </button>

            <button
              type="button"
              data-testid="rs-info-guide-btn"
              onClick={() => setShowInfoGuide((v) => !v)}
              style={{
                background: showInfoGuide ? 'rgba(56, 189, 248, 0.25)' : 'rgba(15, 23, 42, 0.78)',
                color: showInfoGuide ? '#7dd3fc' : '#cbd5e1',
                padding: '6px 12px',
                borderRadius: '7px',
                border: showInfoGuide ? '1px solid #38bdf8' : '1px solid rgba(148, 163, 184, 0.35)',
                cursor: 'pointer',
                display: 'flex',
                alignItems: 'center',
                gap: '6px',
                fontFamily: 'monospace',
                fontSize: '0.76rem',
                fontWeight: 800,
              }}
              title="Open Institutional RS Line Scanner & RS Trend Guide"
            >
              <Info size={14} />
              {showInfoGuide ? 'Hide Guide' : 'Info Guide'}
            </button>

            <button
              type="button"
              onClick={runScanner}
              disabled={loading}
              style={{
                background: 'linear-gradient(135deg, #059669, #10b981)',
                color: '#ffffff',
                padding: '6px 12px',
                borderRadius: '7px',
                border: '1px solid #34d399',
                cursor: 'pointer',
                display: 'flex',
                alignItems: 'center',
                gap: '6px',
                fontFamily: 'monospace',
                fontSize: '0.76rem',
                fontWeight: 800,
              }}
            >
              {loading ? <Loader size={14} className="spin" /> : <RefreshCw size={14} />}
              {loading ? 'Scanning Lakehouse...' : 'Run Fresh RS Scan'}
            </button>

            <div style={{ display: 'flex', alignItems: 'center', gap: '4px' }}>
              <input
                type="email"
                placeholder="alert@email.com"
                value={alertEmail}
                onChange={(e) => setAlertEmail(e.target.value)}
                style={{
                  padding: '5px 8px',
                  borderRadius: '6px',
                  border: '1px solid rgba(148,163,184,0.25)',
                  background: 'rgba(2, 6, 23, 0.7)',
                  color: '#fff',
                  fontSize: '0.74rem',
                  fontFamily: 'monospace',
                  width: '155px',
                }}
              />
              <button
                type="button"
                onClick={handleSendAlert}
                style={{
                  background: 'rgba(59, 130, 246, 0.2)',
                  color: '#60a5fa',
                  padding: '5px 10px',
                  borderRadius: '6px',
                  border: '1px solid rgba(59, 130, 246, 0.45)',
                  cursor: 'pointer',
                  display: 'flex',
                  alignItems: 'center',
                  gap: '5px',
                  fontSize: '0.74rem',
                  fontWeight: 700,
                }}
              >
                <Mail size={13} /> Alert
              </button>
            </div>
          </div>
        </div>

        {/* Interactive KPI Cards Strip (Click any card to activate its filter) */}
        <div
          style={{
            display: 'grid',
            gridTemplateColumns: 'repeat(auto-fit, minmax(175px, 1fr))',
            gap: '0.6rem',
          }}
        >
          {[
            {
              id: 'BLUE_DOT_3D',
              title: '🔵 RS BLUE DOT PIVOTS',
              value: summaryStats.blueDots3d,
              sub: `${summaryStats.blueDotsToday} triggered TODAY ⚡`,
              color: '#00E676',
            },
            {
              id: 'MONSTER_90',
              title: '🏆 RS 90+ MONSTER LEADERS',
              value: summaryStats.rs90Plus,
              sub: 'Top 10% 1Y IBD Relative Strength',
              color: '#38bdf8',
            },
            {
              id: 'POWER_UPTREND',
              title: '🔥 POWER UPTRENDS (85+)',
              value: summaryStats.powerUptrends,
              sub: `${summaryStats.strongUptrends} Strong+ (70+ Meter)`,
              color: '#10b981',
            },
            {
              id: 'CUP_AND_HANDLE',
              title: '☕ CUP & HANDLE / BASES',
              value: summaryStats.cupAndHandles + summaryStats.cupsForming,
              sub: `${summaryStats.cupAndHandles} C&H · ${summaryStats.cupsForming} Cups`,
              color: '#c084fc',
            },
            {
              id: 'NEAR_BUY_POINT',
              title: '🎯 IN / NEAR BUY ZONE',
              value: summaryStats.nearBuyPt,
              sub: 'Within -5% to +3% of Buy Pt (RS≥80)',
              color: '#14b8a6',
            },
            {
              id: 'DUAL_BENCHMARK',
              title: '🚀 DUAL SPY + QQQ HIGH',
              value: summaryStats.dualHighs,
              sub: 'RS Line ≥ 98% vs SPY & QQQ',
              color: '#f59e0b',
            },
            {
              id: 'WATCHLIST',
              title: '⭐ SAVED WATCHLIST',
              value: watchlist.length,
              sub: 'Starred RS Line setups',
              color: '#fbbf24',
            },
          ].map((kpi) => {
            const isAct = activePreset === kpi.id;
            return (
              <div
                key={kpi.id}
                onClick={() => setActivePreset(isAct ? 'ALL' : kpi.id)}
                style={{
                  padding: '0.65rem 0.85rem',
                  borderRadius: '9px',
                  background: isAct ? `${kpi.color}1c` : 'rgba(2, 6, 23, 0.65)',
                  border: isAct ? `1px solid ${kpi.color}` : '1px solid rgba(148, 163, 184, 0.14)',
                  cursor: 'pointer',
                  transition: 'all 0.15s ease',
                }}
              >
                <div style={{ fontSize: '0.66rem', fontFamily: 'monospace', fontWeight: 800, color: kpi.color }}>
                  {kpi.title}
                </div>
                <div
                  style={{
                    fontSize: '1.35rem',
                    fontWeight: 900,
                    fontFamily: 'monospace',
                    color: '#ffffff',
                    marginTop: '2px',
                  }}
                >
                  {kpi.value.toLocaleString()}
                </div>
                <div style={{ fontSize: '0.66rem', color: '#94a3b8', fontFamily: 'monospace' }}>{kpi.sub}</div>
              </div>
            );
          })}
        </div>

        {/* Strategy Preset Ribbon */}
        <div style={{ display: 'flex', alignItems: 'center', gap: '6px', flexWrap: 'wrap' }}>
          {STRATEGY_PRESETS.map((p) => {
            const active = activePreset === p.id;
            const handlePresetClick = () => {
              if (p.id === 'SECTOR_THEME_ETFS') {
                setActivePreset('SECTOR_THEME_ETFS');
                selectEtfMode(etfViewMode === 'STOCKS' ? 'ALL_ETFS' : etfViewMode);
              } else if (
                ['RS_POWER_TREND', 'RS_DTL_BREAKOUT', 'RS_TURNAROUND', 'RS_ROLLING_OVER', 'BLUE_DOT_3D', 'BLUE_DOT_TODAY'].includes(p.id)
              ) {
                setActivePreset(p.id);
              } else {
                setActivePreset(p.id);
                setEtfViewMode('STOCKS');
              }
            };
            return (
              <button
                key={p.id}
                type="button"
                onClick={handlePresetClick}
                title={p.desc}
                style={{
                  padding: '5px 10px',
                  borderRadius: '6px',
                  border: active ? '1px solid #38bdf8' : '1px solid rgba(148, 163, 184, 0.18)',
                  background: active ? 'rgba(56, 189, 248, 0.2)' : 'rgba(15, 23, 42, 0.65)',
                  color: active ? '#38bdf8' : '#cbd5e1',
                  fontFamily: 'monospace',
                  fontSize: '0.73rem',
                  fontWeight: active ? 800 : 600,
                  cursor: 'pointer',
                }}
              >
                {p.label}
                {p.id === 'WATCHLIST' ? ` (${watchlist.length})` : ''}
                {p.id === 'SECTOR_THEME_ETFS' && etfGroupCounts.ALL_ETFS > 0 ? ` (${etfGroupCounts.ALL_ETFS})` : ''}
                {p.id === 'FLASHING_LIVE' && liveAlertsSummary ? ` (${liveAlertsSummary.flashing_count ?? 0})` : ''}
              </button>
            );
          })}
          <button
            type="button"
            onClick={resetAllFilters}
            style={{
              marginLeft: 'auto',
              padding: '5px 10px',
              borderRadius: '6px',
              border: '1px solid rgba(248, 113, 113, 0.35)',
              background: 'rgba(239, 68, 68, 0.12)',
              color: '#f87171',
              fontFamily: 'monospace',
              fontSize: '0.71rem',
              fontWeight: 700,
              cursor: 'pointer',
            }}
          >
            Reset Filters
          </button>
        </div>
      </div>

      {showInfoGuide && (
        <TerminalInfoGuide
          title="RS Line Scanner & RS Trend Institutional Guide"
          accentColor="#38bdf8"
          tabs={RS_LINE_SCANNER_GUIDE_TABS}
          onClose={() => setShowInfoGuide(false)}
        />
      )}

      {/* ===================================================================== */}
      {/* 2. LIVE HIGH-CONVICTION PIVOT RADAR (APPROACHING & BREAKING)          */}
      {/* ===================================================================== */}
      {liveAlerts.length > 0 && (
        <div
          style={{
            padding: '0.8rem 1rem',
            background: 'linear-gradient(135deg, rgba(245, 158, 11, 0.08) 0%, rgba(15, 23, 42, 0.92) 55%, rgba(16, 185, 129, 0.08) 100%)',
            border: '1px solid rgba(245, 158, 11, 0.35)',
            borderRadius: '10px',
          }}
        >
          <div
            style={{
              fontSize: '0.78rem',
              fontWeight: 900,
              color: '#fbbf24',
              fontFamily: 'monospace',
              marginBottom: '8px',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'space-between',
              flexWrap: 'wrap',
              gap: '8px',
            }}
          >
            <div style={{ display: 'flex', alignItems: 'center', gap: '10px', flexWrap: 'wrap' }}>
              <span>🔥 LIVE HIGH-CONVICTION PIVOT RADAR (APPROACHING & BREAKING)</span>
              <div style={{ display: 'inline-flex', alignItems: 'center', gap: '4px' }}>
                {[
                  { id: 'ALL', label: `All (${liveAlerts.length})` },
                  { id: 'FLASHING', label: `⚡ Flashing (${liveAlerts.filter((a) => a.is_flashing).length})` },
                  { id: 'APPROACHING', label: `🎯 Approaching (${liveAlerts.filter((a) => a.state === 'APPROACHING' || a.state === 'AT_PIVOT').length})` },
                  { id: 'BREAKING', label: `🚀 Breaking (${liveAlerts.filter((a) => a.state === 'BREAKING_NOW').length})` },
                ].map((tab) => {
                  const isActive = alertStripFilter === tab.id;
                  return (
                    <button
                      key={tab.id}
                      type="button"
                      onClick={() => setAlertStripFilter(tab.id)}
                      style={{
                        padding: '2px 8px',
                        borderRadius: '999px',
                        fontSize: '0.66rem',
                        fontWeight: 800,
                        fontFamily: 'monospace',
                        cursor: 'pointer',
                        border: isActive ? '1px solid #fbbf24' : '1px solid rgba(148, 163, 184, 0.25)',
                        background: isActive ? 'rgba(245, 158, 11, 0.2)' : 'rgba(15, 23, 42, 0.75)',
                        color: isActive ? '#fde68a' : '#94a3b8',
                      }}
                    >
                      {tab.label}
                    </button>
                  );
                })}
              </div>
            </div>
            {liveAlertsUpdated && (
              <span
                style={{
                  fontSize: '0.67rem',
                  fontWeight: 700,
                  padding: '2px 9px',
                  borderRadius: '999px',
                  background: 'rgba(15, 23, 42, 0.8)',
                  border: '1px solid rgba(251, 191, 36, 0.35)',
                  color: '#cbd5e1',
                }}
              >
                LIVE • {new Date(liveAlertsUpdated).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' })} • Vol ≥ 2M/d
                {liveAlertsSummary
                  ? ` • ${liveAlertsSummary.flashing_count ?? 0} flashing • ${(liveAlertsSummary.filtered_low_conviction ?? 0) + (liveAlertsSummary.vsa_vetoed ?? 0)} filtered`
                  : ` • ${liveAlerts.length} setups`}
              </span>
            )}
          </div>
          {visibleLiveAlerts.length === 0 ? (
            <div style={{ fontSize: '0.73rem', color: '#94a3b8', fontFamily: 'monospace', padding: '6px 2px' }}>
              No setups currently match the {alertStripFilter.toLowerCase()} filter.
            </div>
          ) : (
            <div style={{ display: 'flex', gap: '10px', overflowX: 'auto', paddingBottom: '4px' }}>
              {visibleLiveAlerts.map((alert, i) => {
                const isBreaking = alert.state === 'BREAKING_NOW';
                const isAtPivot = alert.state === 'AT_PIVOT';
                const flashClass = alert.is_flashing
                  ? isBreaking
                    ? 'rs-card-flash-breakout'
                    : 'rs-card-flash-approaching'
                  : '';
                const distVal = Number(alert.pct_above || 0);
                const distStr = `${distVal >= 0 ? '+' : ''}${distVal.toFixed(2)}%`;
                const conv = Number(alert.conviction_score || 0);
                const convColor = conv >= 75 ? '#10b981' : conv >= 62 ? '#fbbf24' : '#94a3b8';
                const volM = alert.volume_metrics || {};
                const vsaM = alert.vsa || {};
                const vaM = alert.value_area || {};
                const pocM = alert.poc || {};

                const pillarTone = (score) => {
                  if ((score || 0) >= 16) return { bg: 'rgba(16, 185, 129, 0.16)', bd: 'rgba(16, 185, 129, 0.45)', fg: '#6ee7b7' };
                  if ((score || 0) >= 11) return { bg: 'rgba(56, 189, 248, 0.14)', bd: 'rgba(56, 189, 248, 0.35)', fg: '#7dd3fc' };
                  return { bg: 'rgba(148, 163, 184, 0.1)', bd: 'rgba(148, 163, 184, 0.25)', fg: '#94a3b8' };
                };
                const volTone = pillarTone(volM.score);
                const vsaTone = pillarTone(vsaM.score);
                const vaTone = pillarTone(vaM.score);
                const pocTone = pillarTone(pocM.score);

                return (
                  <div
                    key={alert.ticker || i}
                    className={flashClass}
                    onClick={() => {
                      if (onTickerClick) onTickerClick(alert.ticker);
                      else {
                        setSelectedTicker(alert.ticker);
                        setSplitView(true);
                      }
                    }}
                    title={(alert.reasons || []).join(' | ')}
                    style={{
                      cursor: 'pointer',
                      background: 'rgba(9, 14, 24, 0.94)',
                      padding: '8px 12px',
                      borderRadius: '8px',
                      border: '1px solid rgba(148, 163, 184, 0.22)',
                      minWidth: '268px',
                      maxWidth: '295px',
                      flexShrink: 0,
                      fontFamily: 'monospace',
                      display: 'flex',
                      flexDirection: 'column',
                      gap: '5px',
                    }}
                  >
                    {/* Row 1: Ticker, Pattern/RS, State + Distance, Conviction Score */}
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '6px' }}>
                      <div style={{ display: 'flex', alignItems: 'center', gap: '5px' }}>
                        <strong style={{ color: '#fff', fontSize: '0.92rem' }}>{alert.ticker}</strong>
                        <span style={{ fontSize: '0.62rem', color: '#94a3b8' }}>
                          {alert.pattern_status === 'c_and_h' ? 'C&H' : alert.is_blue_dot ? '🔵' : 'RS'}
                          {alert.rs_rating ? ` ${alert.rs_rating}` : ''}
                          {alert.avg_daily_vol_50d ? ` • ${(Number(alert.avg_daily_vol_50d) / 1e6).toFixed(1)}M/d` : ''}
                        </span>
                      </div>
                      <div style={{ display: 'flex', alignItems: 'center', gap: '5px' }}>
                        <span
                          style={{
                            fontSize: '0.62rem',
                            fontWeight: 900,
                            padding: '1px 6px',
                            borderRadius: '4px',
                            background: isBreaking ? 'rgba(16, 185, 129, 0.18)' : isAtPivot ? 'rgba(249, 115, 22, 0.2)' : 'rgba(245, 158, 11, 0.16)',
                            color: isBreaking ? '#34d399' : isAtPivot ? '#fb923c' : '#fbbf24',
                          }}
                        >
                          {isBreaking ? '🚀 BREAK' : isAtPivot ? '🔥 AT PIVOT' : '⚡ NEAR'} {distStr}
                        </span>
                        <span
                          style={{
                            fontSize: '0.64rem',
                            fontWeight: 900,
                            padding: '1px 5px',
                            borderRadius: '4px',
                            background: `${convColor}22`,
                            border: `1px solid ${convColor}66`,
                            color: convColor,
                          }}
                          title={`Conviction Grade ${alert.conviction_grade || 'B'} (${alert.bullish_pillars || 0}/4 bullish pillars)`}
                        >
                          {conv}
                        </span>
                      </div>
                    </div>

                    {/* Row 2: Pivot -> Price + Bar Time */}
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', fontSize: '0.69rem', color: '#94a3b8' }}>
                      <span>
                        Pivot: <strong style={{ color: '#cbd5e1' }}>${Number(alert.trigger_price || 0).toFixed(2)}</strong> ➔{' '}
                        <strong style={{ color: '#f8fafc' }}>${Number(alert.price || 0).toFixed(2)}</strong>
                      </span>
                      {alert.time && (
                        <span style={{ fontSize: '0.62rem', color: '#64748b' }}>
                          {new Date(alert.time).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
                        </span>
                      )}
                    </div>

                    {/* Row 3: 4 Conviction Pillar Pills */}
                    <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '4px', marginTop: '1px' }}>
                      <span
                        title={`RVOL Pace: ${volM.pace_rvol ?? '—'}x | 3-Bar Surge: ${volM.vol_surge_3bar ?? '—'}x | U/D Vol: ${volM.up_down_vol_ratio ?? '—'}x (${volM.score ?? 0}/25)`}
                        style={{
                          fontSize: '0.61rem',
                          padding: '2px 5px',
                          borderRadius: '4px',
                          background: volTone.bg,
                          border: `1px solid ${volTone.bd}`,
                          color: volTone.fg,
                          whiteSpace: 'nowrap',
                          overflow: 'hidden',
                          textOverflow: 'ellipsis',
                        }}
                      >
                        {volM.label || `Vol ${volM.score ?? 0}/25`}
                      </span>
                      <span
                        title={`VSA Signal: ${vsaM.signal || 'NEUTRAL'} (${vsaM.score ?? 0}/25)`}
                        style={{
                          fontSize: '0.61rem',
                          padding: '2px 5px',
                          borderRadius: '4px',
                          background: vsaTone.bg,
                          border: `1px solid ${vsaTone.bd}`,
                          color: vsaTone.fg,
                          whiteSpace: 'nowrap',
                          overflow: 'hidden',
                          textOverflow: 'ellipsis',
                        }}
                      >
                        {vsaM.label || `VSA ${vsaM.score ?? 0}/25`}
                      </span>
                      <span
                        title={`Curr VA: $${vaM.curr_val ?? '—'}–$${vaM.curr_vah ?? '—'} | Prev VA: $${vaM.prev_val ?? '—'}–$${vaM.prev_vah ?? '—'} (${vaM.score ?? 0}/25)`}
                        style={{
                          fontSize: '0.61rem',
                          padding: '2px 5px',
                          borderRadius: '4px',
                          background: vaTone.bg,
                          border: `1px solid ${vaTone.bd}`,
                          color: vaTone.fg,
                          whiteSpace: 'nowrap',
                          overflow: 'hidden',
                          textOverflow: 'ellipsis',
                        }}
                      >
                        {vaM.label || `VA ${vaM.score ?? 0}/25`}
                      </span>
                      <span
                        title={`Curr POC: $${pocM.curr_poc ?? '—'} vs Prev POC: $${pocM.prev_poc ?? '—'} | VWAP: $${pocM.vwap ?? '—'} (${pocM.score ?? 0}/25)`}
                        style={{
                          fontSize: '0.61rem',
                          padding: '2px 5px',
                          borderRadius: '4px',
                          background: pocTone.bg,
                          border: `1px solid ${pocTone.bd}`,
                          color: pocTone.fg,
                          whiteSpace: 'nowrap',
                          overflow: 'hidden',
                          textOverflow: 'ellipsis',
                        }}
                      >
                        {pocM.label || `POC ${pocM.score ?? 0}/25`}
                      </span>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      )}

      {/* ===================================================================== */}
      {/* 2B. TOP 3 NEXT-DAY INSTITUTIONAL TRADE IDEAS (LIQUID PLAYBOOK)        */}
      {/* ===================================================================== */}
      {data.length > 0 && (
        <div
          style={{
            background: 'linear-gradient(135deg, rgba(16, 185, 129, 0.08) 0%, rgba(15, 23, 42, 0.95) 55%, rgba(56, 189, 248, 0.08) 100%)',
            border: '1px solid rgba(16, 185, 129, 0.35)',
            borderRadius: '12px',
            padding: '0.85rem 1.05rem',
            boxShadow: '0 8px 24px rgba(0, 0, 0, 0.35)',
          }}
        >
          <div
            style={{
              display: 'flex',
              justifyContent: 'space-between',
              alignItems: 'center',
              flexWrap: 'wrap',
              gap: '8px',
              marginBottom: showNextDayIdeas ? '10px' : '0px',
            }}
          >
            <div style={{ display: 'flex', alignItems: 'center', gap: '10px', flexWrap: 'wrap' }}>
              <span
                style={{
                  fontSize: '0.82rem',
                  fontWeight: 900,
                  color: '#34d399',
                  fontFamily: 'monospace',
                  letterSpacing: '0.03em',
                }}
              >
                🎯 TOP 3 NEXT-DAY INSTITUTIONAL TRADE IDEAS (LIQUID PLAYBOOK)
              </span>
              {lastUpdated && (
                <span
                  style={{
                    fontSize: '0.66rem',
                    padding: '2px 7px',
                    borderRadius: '999px',
                    background: 'rgba(56, 189, 248, 0.14)',
                    border: '1px solid rgba(56, 189, 248, 0.38)',
                    color: '#7dd3fc',
                    fontFamily: 'monospace',
                    fontWeight: 700,
                  }}
                >
                  Scan: {String(lastUpdated).replace('T', ' ').slice(0, 16)}
                </span>
              )}
              <span
                style={{
                  fontSize: '0.68rem',
                  padding: '2px 8px',
                  borderRadius: '999px',
                  background: 'rgba(16, 185, 129, 0.14)',
                  border: '1px solid rgba(16, 185, 129, 0.35)',
                  color: '#a7f3d0',
                  fontFamily: 'monospace',
                  fontWeight: 700,
                }}
              >
                Criteria: Vol ≥ 2M/d • $Vol ≥ $50M/d • IBD RS ≥ 85 • Trend ≥ 85 • Pivot (-5%..+2%) • VDU Coil (&lt;0%) or RVOL Surge (≥0%)
              </span>
              {nextDayPlaybook.usedFallback && (
                <span
                  style={{
                    fontSize: '0.66rem',
                    padding: '2px 8px',
                    borderRadius: '999px',
                    background: 'rgba(245, 158, 11, 0.16)',
                    border: '1px solid rgba(245, 158, 11, 0.45)',
                    color: '#fbbf24',
                    fontFamily: 'monospace',
                    fontWeight: 800,
                  }}
                >
                  Expanded Tier Applied
                </span>
              )}
            </div>
            <button
              type="button"
              onClick={() => setShowNextDayIdeas((prev) => !prev)}
              style={{
                padding: '3px 10px',
                borderRadius: '6px',
                border: '1px solid rgba(56, 189, 248, 0.35)',
                background: 'rgba(15, 23, 42, 0.8)',
                color: '#38bdf8',
                fontFamily: 'monospace',
                fontSize: '0.68rem',
                fontWeight: 700,
                cursor: 'pointer',
              }}
            >
              {showNextDayIdeas ? '▲ Hide Playbook' : '▼ Show Top 3 Ideas'}
            </button>
          </div>

          {showNextDayIdeas && nextDayIdeas.length === 0 && (
            <div
              style={{
                padding: '0.65rem 0.85rem',
                borderRadius: '8px',
                background: 'rgba(15, 23, 42, 0.72)',
                border: '1px solid rgba(148, 163, 184, 0.2)',
                color: '#94a3b8',
                fontFamily: 'monospace',
                fontSize: '0.74rem',
              }}
            >
              No liquid institutional leaders currently qualify under either Strict or Expanded Stage-2A pivot rules — remain defensive and wait for bases to tighten near pivots.
            </div>
          )}

          {showNextDayIdeas && nextDayIdeas.length > 0 && (
            <div
              style={{
                display: 'grid',
                gridTemplateColumns: 'repeat(auto-fit, minmax(310px, 1fr))',
                gap: '12px',
              }}
            >
              {nextDayIdeas.map((idea, idx) => {
                const dist = Number(idea.dist_to_pivot_pct || 0);
                const rankColors = ['#10b981', '#38bdf8', '#f59e0b'];
                const accent = rankColors[idx] || '#10b981';
                return (
                  <div
                    key={idea.ticker}
                    style={{
                      background: 'rgba(9, 14, 24, 0.92)',
                      border: `1px solid ${accent}55`,
                      borderLeft: `4px solid ${accent}`,
                      borderRadius: '10px',
                      padding: '0.75rem 0.9rem',
                      display: 'flex',
                      flexDirection: 'column',
                      gap: '7px',
                      fontFamily: 'monospace',
                    }}
                  >
                    {/* Top Row: Rank, Ticker, Price, Conviction & Pattern */}
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '6px' }}>
                      <div style={{ display: 'flex', alignItems: 'center', gap: '7px' }}>
                        <span
                          style={{
                            padding: '2px 7px',
                            borderRadius: '4px',
                            background: `${accent}22`,
                            border: `1px solid ${accent}`,
                            color: accent,
                            fontSize: '0.68rem',
                            fontWeight: 900,
                          }}
                        >
                          #{idx + 1} IDEA
                        </span>
                        <strong
                          onClick={() => {
                            setSelectedTicker(idea.ticker);
                            setSplitView(true);
                          }}
                          style={{
                            fontSize: '1.05rem',
                            color: '#fff',
                            cursor: 'pointer',
                            textDecoration: 'underline',
                            textDecorationColor: accent,
                          }}
                        >
                          {idea.ticker}
                        </strong>
                        <span style={{ fontSize: '0.88rem', color: '#e2e8f0', fontWeight: 800 }}>
                          ${Number(idea.price || 0).toFixed(2)}
                        </span>
                      </div>

                      <div style={{ display: 'flex', alignItems: 'center', gap: '5px' }}>
                        <span
                          style={{
                            padding: '2px 6px',
                            borderRadius: '4px',
                            background: 'rgba(16, 185, 129, 0.16)',
                            border: '1px solid rgba(16, 185, 129, 0.4)',
                            color: '#34d399',
                            fontSize: '0.65rem',
                            fontWeight: 800,
                          }}
                        >
                          🔥 Trend {idea.trend_strength_score || idea.rs_rating}/99
                        </span>
                        <span
                          style={{
                            padding: '2px 6px',
                            borderRadius: '4px',
                            background: 'rgba(56, 189, 248, 0.16)',
                            border: '1px solid rgba(56, 189, 248, 0.4)',
                            color: '#38bdf8',
                            fontSize: '0.65rem',
                            fontWeight: 800,
                          }}
                        >
                          RS {idea.rs_rating}
                        </span>
                      </div>
                    </div>

                    {/* Badges Row: Base Pattern, Liquidity, RVOL */}
                    <div style={{ display: 'flex', flexWrap: 'wrap', gap: '5px', alignItems: 'center' }}>
                      <span
                        style={{
                          fontSize: '0.65rem',
                          padding: '1px 6px',
                          borderRadius: '4px',
                          background: 'rgba(245, 158, 11, 0.15)',
                          border: '1px solid rgba(245, 158, 11, 0.4)',
                          color: '#fbbf24',
                          fontWeight: 800,
                        }}
                      >
                        {idea.pattern_status === 'c_and_h'
                          ? '🏆 Cup w/ Handle'
                          : idea.pattern_status === 'cup'
                            ? '☕ Cup Base'
                            : '🚀 Stage 2A Pivot'}
                      </span>
                      {idea.is_blue_dot && (
                        <span
                          style={{
                            fontSize: '0.65rem',
                            padding: '1px 6px',
                            borderRadius: '4px',
                            background: 'rgba(56, 189, 248, 0.2)',
                            border: '1px solid #38bdf8',
                            color: '#7dd3fc',
                            fontWeight: 800,
                          }}
                        >
                          🔵 RS Blue Dot
                        </span>
                      )}
                      <span
                        style={{
                          fontSize: '0.65rem',
                          padding: '1px 6px',
                          borderRadius: '4px',
                          background: 'rgba(148, 163, 184, 0.12)',
                          color: '#cbd5e1',
                          fontWeight: 700,
                        }}
                      >
                        💧 {idea.volM.toFixed(2)}M sh/d ($
                        {idea.dvolM >= 1000 ? `${(idea.dvolM / 1000).toFixed(2)}B` : `${Math.round(idea.dvolM)}M`}/d)
                      </span>
                      <span
                        style={{
                          fontSize: '0.65rem',
                          padding: '1px 6px',
                          borderRadius: '4px',
                          background:
                            idea.volMode === 'VDU_COIL'
                              ? 'rgba(34, 211, 238, 0.14)'
                              : idea.volMode === 'SURGE'
                                ? 'rgba(16, 185, 129, 0.14)'
                                : 'rgba(148, 163, 184, 0.14)',
                          border:
                            idea.volMode === 'VDU_COIL'
                              ? '1px solid rgba(34, 211, 238, 0.38)'
                              : idea.volMode === 'SURGE'
                                ? '1px solid rgba(16, 185, 129, 0.38)'
                                : '1px solid rgba(148, 163, 184, 0.25)',
                          color:
                            idea.volMode === 'VDU_COIL'
                              ? '#22d3ee'
                              : idea.volMode === 'SURGE'
                                ? '#34d399'
                                : '#cbd5e1',
                          fontWeight: 800,
                        }}
                      >
                        {idea.volMode === 'VDU_COIL'
                          ? `🔇 ${Number(idea.daily_rvol || 0).toFixed(2)}x VDU Coil`
                          : idea.volMode === 'SURGE'
                            ? `⚡ ${Number(idea.daily_rvol || 0).toFixed(2)}x RVOL Surge`
                            : `📊 ${Number(idea.daily_rvol || 0).toFixed(2)}x RVOL`}
                      </span>
                    </div>

                    {/* Execution Levels Box */}
                    <div
                      style={{
                        display: 'grid',
                        gridTemplateColumns: 'repeat(3, 1fr)',
                        gap: '6px',
                        background: 'rgba(15, 23, 42, 0.85)',
                        border: '1px solid rgba(148, 163, 184, 0.15)',
                        borderRadius: '6px',
                        padding: '6px 8px',
                        fontSize: '0.67rem',
                      }}
                    >
                      <div>
                        <div style={{ color: '#64748b', fontSize: '0.6rem' }}>BUY POINT (PIVOT)</div>
                        <div style={{ color: '#10b981', fontWeight: 900 }}>
                          ${idea.buyPt.toFixed(2)}{' '}
                          <span style={{ color: '#38bdf8', fontSize: '0.61rem' }}>
                            ({dist >= 0 ? `+${dist.toFixed(1)}%` : `${dist.toFixed(1)}%`})
                          </span>
                        </div>
                      </div>
                      <div>
                        <div style={{ color: '#64748b', fontSize: '0.6rem' }}>5% BUY ZONE</div>
                        <div style={{ color: '#e2e8f0', fontWeight: 700 }}>
                          ${idea.buyPt.toFixed(2)}–${idea.buyZoneHigh.toFixed(2)}
                        </div>
                      </div>
                      <div>
                        <div style={{ color: '#64748b', fontSize: '0.6rem' }}>STOP (-7.5%) / TARGET</div>
                        <div>
                          <span style={{ color: '#f87171', fontWeight: 800 }}>${idea.stopLoss.toFixed(2)}</span>
                          <span style={{ color: '#64748b' }}> / </span>
                          <span style={{ color: '#34d399', fontWeight: 800 }}>${idea.target20.toFixed(2)}</span>
                        </div>
                      </div>
                    </div>

                    {/* Thesis + Quick Action Buttons */}
                    <div
                      style={{
                        display: 'flex',
                        justifyContent: 'space-between',
                        alignItems: 'center',
                        gap: '8px',
                        marginTop: '2px',
                      }}
                    >
                      <span style={{ fontSize: '0.65rem', color: '#94a3b8', lineHeight: 1.35 }}>{idea.thesis}</span>
                      <div style={{ display: 'flex', gap: '5px', flexShrink: 0 }}>
                        <button
                          type="button"
                          onClick={() => {
                            setSelectedTicker(idea.ticker);
                            setSplitView(true);
                          }}
                          style={{
                            padding: '4px 8px',
                            borderRadius: '5px',
                            border: '1px solid rgba(56, 189, 248, 0.4)',
                            background: 'rgba(56, 189, 248, 0.14)',
                            color: '#38bdf8',
                            fontSize: '0.65rem',
                            fontWeight: 800,
                            cursor: 'pointer',
                            fontFamily: 'monospace',
                          }}
                        >
                          RS Dock
                        </button>
                        {onTickerClick && (
                          <button
                            type="button"
                            onClick={() => onTickerClick(idea.ticker)}
                            style={{
                              padding: '4px 8px',
                              borderRadius: '5px',
                              border: '1px solid rgba(16, 185, 129, 0.45)',
                              background: 'rgba(16, 185, 129, 0.16)',
                              color: '#10b981',
                              fontSize: '0.65rem',
                              fontWeight: 800,
                              cursor: 'pointer',
                              fontFamily: 'monospace',
                            }}
                          >
                            Deep Chart ↗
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
      )}

      {/* ===================================================================== */}
      {/* 3. MULTI-FACTOR QUANT FILTER BAR                                      */}
      {/* ===================================================================== */}
      <div
        style={{
          background: 'rgba(15, 23, 42, 0.85)',
          border: '1px solid rgba(148, 163, 184, 0.16)',
          borderRadius: '10px',
          padding: '0.85rem 1rem',
          display: 'flex',
          flexWrap: 'wrap',
          gap: '14px',
          alignItems: 'flex-end',
        }}
      >
        {/* Ticker Search */}
        <div>
          <label style={{ display: 'block', fontSize: '0.68rem', color: '#94a3b8', fontFamily: 'monospace', marginBottom: '4px' }}>
            SEARCH TICKER
          </label>
          <div
            style={{
              display: 'flex',
              alignItems: 'center',
              background: '#090d16',
              border: '1px solid rgba(56, 189, 248, 0.35)',
              borderRadius: '6px',
              padding: '4px 8px',
            }}
          >
            <Search size={13} color="#38bdf8" style={{ marginRight: '5px' }} />
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="NVDA, SOFI, PLTR..."
              style={{
                background: 'transparent',
                border: 'none',
                outline: 'none',
                color: '#fff',
                fontFamily: 'monospace',
                fontSize: '0.76rem',
                width: '125px',
              }}
            />
            {searchQuery && (
              <X
                size={12}
                color="#94a3b8"
                style={{ cursor: 'pointer' }}
                onClick={() => setSearchQuery('')}
              />
            )}
          </div>
        </div>

        {/* Min RS Rating */}
        <div>
          <label style={{ display: 'block', fontSize: '0.68rem', color: '#94a3b8', fontFamily: 'monospace', marginBottom: '4px' }}>
            MIN RS RATING
          </label>
          <div style={{ display: 'flex', alignItems: 'center', gap: '4px' }}>
            {[50, 70, 80, 85, 90, 95].map((val) => (
              <button
                key={val}
                type="button"
                onClick={() => setMinRating(val)}
                style={{
                  padding: '4px 7px',
                  borderRadius: '5px',
                  border: minRating === val ? '1px solid #10b981' : '1px solid rgba(148,163,184,0.2)',
                  background: minRating === val ? 'rgba(16, 185, 129, 0.2)' : '#090d16',
                  color: minRating === val ? '#10b981' : '#94a3b8',
                  fontFamily: 'monospace',
                  fontSize: '0.72rem',
                  fontWeight: minRating === val ? 800 : 600,
                  cursor: 'pointer',
                }}
              >
                {val}+
              </button>
            ))}
          </div>
        </div>

        {/* Trend Strength Meter Filter */}
        <div>
          <label
            style={{
              display: 'block',
              fontSize: '0.68rem',
              color: '#00E676',
              fontFamily: 'monospace',
              fontWeight: 800,
              marginBottom: '4px',
            }}
          >
            🔥 TREND STRENGTH METER
          </label>
          <div style={{ display: 'flex', alignItems: 'center', gap: '4px' }}>
            {[
              { val: 0, label: 'Any' },
              { val: 55, label: '55+ Dev' },
              { val: 70, label: '70+ Strong' },
              { val: 85, label: '85+ Power' },
            ].map((opt) => {
              const active = minTrendScore === opt.val;
              return (
                <button
                  key={opt.val}
                  type="button"
                  onClick={() => setMinTrendScore(opt.val)}
                  style={{
                    padding: '4px 7px',
                    borderRadius: '5px',
                    border: active ? '1px solid #00E676' : '1px solid rgba(148,163,184,0.2)',
                    background: active ? 'rgba(0, 230, 118, 0.2)' : '#090d16',
                    color: active ? '#00E676' : '#94a3b8',
                    fontFamily: 'monospace',
                    fontSize: '0.72rem',
                    fontWeight: active ? 800 : 600,
                    cursor: 'pointer',
                  }}
                >
                  {opt.label}
                </button>
              );
            })}
          </div>
        </div>

        {/* RS Horizon Peak Filter */}
        <div>
          <label style={{ display: 'block', fontSize: '0.68rem', color: '#94a3b8', fontFamily: 'monospace', marginBottom: '4px' }}>
            RS HIGH HORIZON
          </label>
          <select
            value={rsBadgeFilter}
            onChange={(e) => setRsBadgeFilter(e.target.value)}
            style={{
              padding: '5px 8px',
              background: '#090d16',
              border: '1px solid rgba(148,163,184,0.25)',
              color: '#e2e8f0',
              borderRadius: '6px',
              fontFamily: 'monospace',
              fontSize: '0.74rem',
            }}
          >
            <option value="ALL">All RS Horizons</option>
            <option value="12M RS High">⭐ 12M RS New High</option>
            <option value="6M RS High">🌟 6M RS High</option>
            <option value="3M RS High">📈 3M RS High</option>
            <option value="1M RS High">⚡ 1M RS High</option>
          </select>
        </div>

        {/* Base Pattern Filter */}
        <div>
          <label style={{ display: 'block', fontSize: '0.68rem', color: '#94a3b8', fontFamily: 'monospace', marginBottom: '4px' }}>
            MARKET-SURGE PATTERN
          </label>
          <select
            value={patternFilter}
            onChange={(e) => setPatternFilter(e.target.value)}
            style={{
              padding: '5px 8px',
              background: '#090d16',
              border: '1px solid rgba(148,163,184,0.25)',
              color: '#e2e8f0',
              borderRadius: '6px',
              fontFamily: 'monospace',
              fontSize: '0.74rem',
            }}
          >
            <option value="ALL">All Base Structures</option>
            <option value="c_and_h">☕ Cup with Handle Only</option>
            <option value="cup">◡ Forming Cup Base</option>
            <option value="ANY_BASE">🏆 Any Cup / Handle Base</option>
          </select>
        </div>

        {/* Weinstein Stage Filter */}
        <div>
          <label style={{ display: 'block', fontSize: '0.68rem', color: '#94a3b8', fontFamily: 'monospace', marginBottom: '4px' }}>
            STAGE &amp; MA STRUCTURE
          </label>
          <select
            value={stageFilter}
            onChange={(e) => setStageFilter(e.target.value)}
            style={{
              padding: '5px 8px',
              background: '#090d16',
              border: '1px solid rgba(148,163,184,0.25)',
              color: '#e2e8f0',
              borderRadius: '6px',
              fontFamily: 'monospace',
              fontSize: '0.74rem',
            }}
          >
            <option value="ALL">All Stages</option>
            <option value="Stage 2A Pivot">🟢 Stage 2A Pivot (Near Buy Pt)</option>
            <option value="Stage 2 Markup">🔵 Stage 2 Markup (&gt;10W/40W)</option>
            <option value="Stage 2 Pullback">🟡 Stage 2 Pullback (&gt;40W)</option>
            <option value="Stage 1 Basing">⚪ Stage 1 Basing</option>
          </select>
        </div>

        {/* Min Daily Trading Volume (Shares/Day — O'Neil / MarketSurge Standard) */}
        <div>
          <label
            style={{
              display: 'block',
              fontSize: '0.68rem',
              color: '#00E676',
              fontFamily: 'monospace',
              fontWeight: 800,
              marginBottom: '4px',
            }}
          >
            DAILY VOLUME (SHARES/DAY)
          </label>
          <div style={{ display: 'flex', alignItems: 'center', gap: '4px', flexWrap: 'wrap' }}>
            {[
              { min: 0, max: 0, label: 'Any', title: 'No daily share volume filter' },
              { min: 250000, max: 0, label: '250K+', title: 'At least 250,000 shares/day' },
              { min: 400000, max: 0, label: '400K+ (IBD)', title: "William O'Neil / MarketSurge 400K+ institutional floor" },
              { min: 500000, max: 0, label: '500K+', title: 'At least 500,000 shares/day' },
              { min: 1000000, max: 0, label: '1M+', title: 'At least 1,000,000 shares/day' },
              { min: 2000000, max: 0, label: '2M+', title: 'At least 2,000,000 shares/day' },
              { min: 5000000, max: 0, label: '5M+', title: 'At least 5,000,000 shares/day' },
              { min: 10000000, max: 0, label: '10M+', title: 'At least 10,000,000 shares/day (Mega Liquidity)' },
              { min: 400000, max: 5000000, label: '≤5M', title: '400K to 5M shares/day (Under 5M)' },
              { min: 5000000, max: 10000000, label: '5M–10M', title: 'Between 5M and 10M shares/day' },
              { min: 400000, max: 10000000, label: '≤10M', title: '400K to 10M shares/day (Under 10M)' },
            ].map((opt) => {
              const active = minDailyVol === opt.min && maxDailyVol === opt.max;
              return (
                <button
                  key={opt.label}
                  type="button"
                  title={opt.title}
                  onClick={() => {
                    setMinDailyVol(opt.min);
                    setMaxDailyVol(opt.max);
                  }}
                  style={{
                    padding: '4px 7px',
                    borderRadius: '5px',
                    border: active ? '1px solid #00E676' : '1px solid rgba(148,163,184,0.2)',
                    background: active ? 'rgba(0, 230, 118, 0.18)' : '#090d16',
                    color: active ? '#00E676' : '#94a3b8',
                    fontFamily: 'monospace',
                    fontSize: '0.71rem',
                    fontWeight: active ? 800 : 600,
                    cursor: 'pointer',
                  }}
                >
                  {opt.label}
                </button>
              );
            })}
          </div>
        </div>

        {/* Min Daily Relative Volume (RVOL vs 50D Avg) */}
        <div>
          <label style={{ display: 'block', fontSize: '0.68rem', color: '#94a3b8', fontFamily: 'monospace', marginBottom: '4px' }}>
            DAILY RVOL (VS 50D)
          </label>
          <select
            value={minDailyRvol}
            onChange={(e) => setMinDailyRvol(Number(e.target.value))}
            style={{
              padding: '5px 8px',
              background: '#090d16',
              border: '1px solid rgba(148,163,184,0.25)',
              color: '#e2e8f0',
              borderRadius: '6px',
              fontFamily: 'monospace',
              fontSize: '0.74rem',
            }}
          >
            <option value={0}>Any Daily RVOL</option>
            <option value={1.0}>≥ 1.0x (Above 50D Avg)</option>
            <option value={1.25}>≥ 1.25x (+25% Vol)</option>
            <option value={1.4}>🔥 ≥ 1.4x (+40% IBD Breakout)</option>
            <option value={2.0}>🚀 ≥ 2.0x (200% Surge)</option>
          </select>
        </div>

        {/* Universe / Sector & Theme ETF Bird's-Eye View Mode */}
        <div data-testid="rs-etf-mode-bar">
          <label
            style={{
              display: 'block',
              fontSize: '0.68rem',
              color: isEtfMode ? '#38bdf8' : '#94a3b8',
              fontFamily: 'monospace',
              fontWeight: 800,
              marginBottom: '4px',
            }}
          >
            UNIVERSE / ETF VIEW (BIRD&apos;S-EYE)
          </label>
          <div style={{ display: 'flex', alignItems: 'center', gap: '4px', flexWrap: 'wrap' }}>
            {[
              { id: 'STOCKS', label: '📈 Stocks', color: '#10b981' },
              { id: 'ALL_ETFS', label: `🦅 All Sector/Theme ETFs (${etfGroupCounts.ALL_ETFS})`, color: '#38bdf8' },
              { id: 'SECTOR', label: `🏛️ ${etfGroupCounts.SECTOR} Sectors`, color: '#38bdf8' },
              { id: 'THEME', label: `🎯 ${etfGroupCounts.THEME} Themes`, color: '#a78bfa' },
              { id: 'INDEX', label: `📊 ${etfGroupCounts.INDEX} Indexes`, color: '#fbbf24' },
            ].map((opt) => {
              const active =
                opt.id === 'STOCKS' ? !isEtfMode : isEtfMode && (etfViewMode === opt.id || (opt.id === 'ALL_ETFS' && etfViewMode === 'STOCKS'));
              return (
                <button
                  key={opt.id}
                  type="button"
                  data-testid={`rs-etf-btn-${opt.id}`}
                  onClick={() => selectEtfMode(opt.id)}
                  style={{
                    padding: '4px 7px',
                    borderRadius: '5px',
                    border: active ? `1px solid ${opt.color}` : '1px solid rgba(148,163,184,0.2)',
                    background: active ? `${opt.color}26` : '#090d16',
                    color: active ? opt.color : '#94a3b8',
                    fontFamily: 'monospace',
                    fontSize: '0.71rem',
                    fontWeight: active ? 800 : 600,
                    cursor: 'pointer',
                    whiteSpace: 'nowrap',
                  }}
                >
                  {opt.label}
                </button>
              );
            })}
          </div>
        </div>

        {/* Sector Filter (Canonical GICS) */}
        <div>
          <label style={{ display: 'block', fontSize: '0.68rem', color: sectorFilter !== 'ALL' ? '#38bdf8' : '#94a3b8', fontFamily: 'monospace', fontWeight: sectorFilter !== 'ALL' ? 800 : 600, marginBottom: '4px' }}>
            SECTOR
          </label>
          <select
            data-testid="rs-sector-filter"
            value={sectorFilter}
            onChange={(e) => setSectorFilter(e.target.value)}
            style={{
              padding: '5px 8px',
              background: sectorFilter !== 'ALL' ? 'rgba(56, 189, 248, 0.14)' : '#090d16',
              border: sectorFilter !== 'ALL' ? '1px solid #38bdf8' : '1px solid rgba(148,163,184,0.25)',
              color: sectorFilter !== 'ALL' ? '#7dd3fc' : '#e2e8f0',
              borderRadius: '6px',
              fontFamily: 'monospace',
              fontSize: '0.74rem',
              fontWeight: sectorFilter !== 'ALL' ? 700 : 500,
              maxWidth: '195px',
            }}
          >
            <option value="ALL">All Sectors ({data.length})</option>
            {sectorOptions.map(([sec, cnt]) => (
              <option key={sec} value={sec}>
                {sec} ({cnt})
              </option>
            ))}
          </select>
        </div>

        {/* Theme / ETF Group Filter */}
        <div>
          <label style={{ display: 'block', fontSize: '0.68rem', color: themeFilter !== 'ALL' ? '#a78bfa' : '#94a3b8', fontFamily: 'monospace', fontWeight: themeFilter !== 'ALL' ? 800 : 600, marginBottom: '4px' }}>
            THEME / ETF GROUP
          </label>
          <select
            data-testid="rs-theme-filter"
            value={themeFilter}
            onChange={(e) => setThemeFilter(e.target.value)}
            style={{
              padding: '5px 8px',
              background: themeFilter !== 'ALL' ? 'rgba(167, 139, 250, 0.16)' : '#090d16',
              border: themeFilter !== 'ALL' ? '1px solid #a78bfa' : '1px solid rgba(148,163,184,0.25)',
              color: themeFilter !== 'ALL' ? '#ddd6fe' : '#e2e8f0',
              borderRadius: '6px',
              fontFamily: 'monospace',
              fontSize: '0.74rem',
              fontWeight: themeFilter !== 'ALL' ? 700 : 500,
              maxWidth: '215px',
            }}
          >
            <option value="ALL">All Themes ({themeOptions.length})</option>
            {themeOptions.map(([th, cnt]) => (
              <option key={th} value={th}>
                {th} ({cnt})
              </option>
            ))}
          </select>
        </div>

        {/* Min Liquidity ($M/day Dollar Volume) */}
        <div>
          <label style={{ display: 'block', fontSize: '0.68rem', color: '#94a3b8', fontFamily: 'monospace', marginBottom: '4px' }}>
            MIN DOLLAR VOL ($M/D)
          </label>
          <select
            value={minDollarVol}
            onChange={(e) => setMinDollarVol(Number(e.target.value))}
            style={{
              padding: '5px 8px',
              background: '#090d16',
              border: '1px solid rgba(148,163,184,0.25)',
              color: '#e2e8f0',
              borderRadius: '6px',
              fontFamily: 'monospace',
              fontSize: '0.74rem',
            }}
          >
            <option value={0}>Any ($0M+)</option>
            <option value={2}>$2M+ / day</option>
            <option value={10}>$10M+ / day (Liquid)</option>
            <option value={25}>$25M+ / day (Institutional)</option>
            <option value={50}>$50M+ / day (Heavy Inst)</option>
          </select>
        </div>

        {/* ADR% Range */}
        <div>
          <label style={{ display: 'block', fontSize: '0.68rem', color: '#94a3b8', fontFamily: 'monospace', marginBottom: '4px' }}>
            ADR% RANGE
          </label>
          <div style={{ display: 'flex', gap: '4px', alignItems: 'center' }}>
            <input
              type="number"
              value={minAdr}
              onChange={(e) => setMinAdr(Number(e.target.value))}
              style={{
                width: '44px',
                padding: '4px 6px',
                background: '#090d16',
                border: '1px solid rgba(148,163,184,0.25)',
                color: '#fff',
                borderRadius: '5px',
                fontFamily: 'monospace',
                fontSize: '0.74rem',
              }}
            />
            <span style={{ color: '#64748b' }}>-</span>
            <input
              type="number"
              value={maxAdr}
              onChange={(e) => setMaxAdr(Number(e.target.value))}
              style={{
                width: '44px',
                padding: '4px 6px',
                background: '#090d16',
                border: '1px solid rgba(148,163,184,0.25)',
                color: '#fff',
                borderRadius: '5px',
                fontFamily: 'monospace',
                fontSize: '0.74rem',
              }}
            />
          </div>
        </div>

        {/* Ross Haber Personality */}
        <div>
          <label style={{ display: 'block', fontSize: '0.68rem', color: '#94a3b8', fontFamily: 'monospace', marginBottom: '4px' }}>
            STOCK PERSONALITY
          </label>
          <div style={{ display: 'flex', gap: '4px' }}>
            {[
              { key: 'ALL', label: 'All' },
              { key: 'TIGHT', label: '🟢 ≤3.5%' },
              { key: 'IN_BETWEEN', label: '🟡 3.5-6%' },
              { key: 'WIDE', label: '🔴 >6%' },
            ].map((opt) => (
              <button
                key={opt.key}
                type="button"
                onClick={() => setPersonalityFilter(opt.key)}
                style={{
                  background: personalityFilter === opt.key ? 'rgba(56, 189, 248, 0.2)' : '#090d16',
                  color: personalityFilter === opt.key ? '#38bdf8' : '#94a3b8',
                  border:
                    personalityFilter === opt.key
                      ? '1px solid #38bdf8'
                      : '1px solid rgba(148,163,184,0.2)',
                  padding: '4px 7px',
                  borderRadius: '5px',
                  fontSize: '0.72rem',
                  fontFamily: 'monospace',
                  cursor: 'pointer',
                  fontWeight: personalityFilter === opt.key ? 800 : 500,
                }}
              >
                {opt.label}
              </button>
            ))}
          </div>
        </div>

        {/* Checkboxes */}
        <div style={{ display: 'flex', alignItems: 'center', gap: '12px', paddingBottom: '3px', flexWrap: 'wrap' }}>
          <label
            style={{
              display: 'flex',
              alignItems: 'center',
              gap: '5px',
              cursor: 'pointer',
              color: '#00E676',
              fontWeight: 800,
              fontSize: '0.74rem',
              fontFamily: 'monospace',
            }}
          >
            <input
              type="checkbox"
              checked={blueDotOnly}
              onChange={(e) => setBlueDotOnly(e.target.checked)}
            />
            🔵 Blue Dot (3D)
          </label>
          <label
            style={{
              display: 'flex',
              alignItems: 'center',
              gap: '5px',
              cursor: 'pointer',
              color: '#cbd5e1',
              fontSize: '0.74rem',
              fontFamily: 'monospace',
            }}
          >
            <input
              type="checkbox"
              checked={zacksOnly}
              onChange={(e) => setZacksOnly(e.target.checked)}
            />
            🔥 Zacks #1 &amp; #2
          </label>
          <label
            style={{
              display: 'flex',
              alignItems: 'center',
              gap: '5px',
              cursor: 'pointer',
              color: '#cbd5e1',
              fontSize: '0.74rem',
              fontFamily: 'monospace',
            }}
          >
            <input
              type="checkbox"
              checked={skipEarnings}
              onChange={(e) => setSkipEarnings(e.target.checked)}
            />
            🛡️ Skip Earnings ≤14d
          </label>
          <label
            title="Show only stocks whose Sector is Top 4/11 or Theme is Top 7/26 (O'Neil Leading Stock in Leading Group)"
            style={{
              display: 'flex',
              alignItems: 'center',
              gap: '5px',
              cursor: 'pointer',
              color: leadingGroupsOnly ? '#fde68a' : '#cbd5e1',
              fontSize: '0.74rem',
              fontFamily: 'monospace',
              fontWeight: leadingGroupsOnly ? 800 : 500,
            }}
          >
            <input
              type="checkbox"
              data-testid="rs-leading-groups-checkbox"
              checked={leadingGroupsOnly}
              onChange={(e) => setLeadingGroupsOnly(e.target.checked)}
            />
            🏆 Leading Groups Only
          </label>
        </div>
      </div>

      {/* ===================================================================== */}
      {/* 3B. BIRD'S-EYE ETF ROTATION SUMMARY BAR (WHEN IN ETF VIEW MODE)       */}
      {/* ===================================================================== */}
      {isEtfMode && (
        <div
          data-testid="rs-etf-rotation-bar"
          style={{
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            flexWrap: 'wrap',
            gap: '8px',
            padding: '0.6rem 0.9rem',
            borderRadius: '10px',
            background: 'linear-gradient(90deg, rgba(56, 189, 248, 0.10), rgba(15, 23, 42, 0.95) 55%, rgba(167, 139, 250, 0.12))',
            border: '1px solid rgba(56, 189, 248, 0.35)',
            fontFamily: 'monospace',
            fontSize: '0.72rem',
          }}
        >
          <div style={{ display: 'flex', alignItems: 'center', gap: '8px', flexWrap: 'wrap' }}>
            <strong style={{ color: '#7dd3fc' }}>
              🦅 BIRD&apos;S-EYE ETF ROTATION ({etfViewMode === 'SECTOR' ? '11 Sectors' : etfViewMode === 'THEME' ? '26 Themes' : etfViewMode === 'INDEX' ? '5 Indexes' : `${etfGroupCounts.ALL_ETFS} Sector/Theme ETFs`})
            </strong>
            <div style={{ display: 'inline-flex', alignItems: 'center', gap: '3px', padding: '2px', borderRadius: '7px', background: 'rgba(6, 10, 18, 0.85)', border: '1px solid rgba(148, 163, 184, 0.25)' }}>
              {[
                { id: 'PRICE', label: '💲 Price RS (vs SPY)', col: '#38bdf8' },
                { id: 'BREADTH', label: '📊 SMA Breadth RS (% > 20/50/200 SMA)', col: '#10b981' },
              ].map((bOpt) => {
                const bAct = etfRsBasis === bOpt.id;
                return (
                  <button
                    key={bOpt.id}
                    type="button"
                    data-testid={`rs-etf-basis-${bOpt.id}`}
                    onClick={() => {
                      setEtfRsBasis(bOpt.id);
                      if (
                        bOpt.id === 'BREADTH' &&
                        (sectorThemeEtfs.length === 0 || sectorThemeEtfs[0]?.breadth_composite == null)
                      ) {
                        fetchData();
                      }
                    }}
                    style={{
                      padding: '3px 8px',
                      borderRadius: '5px',
                      border: bAct ? `1px solid ${bOpt.col}` : '1px solid transparent',
                      background: bAct ? `${bOpt.col}28` : 'transparent',
                      color: bAct ? bOpt.col : '#94a3b8',
                      fontFamily: 'monospace',
                      fontSize: '0.68rem',
                      fontWeight: bAct ? 800 : 600,
                      cursor: 'pointer',
                      whiteSpace: 'nowrap',
                    }}
                  >
                    {bOpt.label}
                  </button>
                );
              })}
            </div>
            <span style={{ color: '#64748b', fontSize: '0.65rem' }}>
              {etfRsBasis === 'BREADTH' ? 'RRG_SMA % above 20/50/200 SMA • Click regime:' : 'Stock floors bypassed • Click regime:'}
            </span>
          </div>
          <div style={{ display: 'flex', alignItems: 'center', gap: '6px', flexWrap: 'wrap' }}>
            {[
              { id: 'RS_POWER_TREND', label: `🚀 RS Power Trend (${etfRegimeCounts.RS_POWER_TREND})`, col: '#34d399' },
              { id: 'RS_DTL_BREAKOUT', label: `⚡ RS DTL Breakout (${etfRegimeCounts.RS_DTL_BREAKOUT})`, col: '#38bdf8' },
              { id: 'RS_TURNAROUND', label: `🌱 RS Turnaround/Coil (${etfRegimeCounts.RS_TURNAROUND})`, col: '#fbbf24' },
              { id: 'RS_ROLLING_OVER', label: `⚠️ RS Rolling Over (${etfRegimeCounts.RS_ROLLING_OVER})`, col: '#f87171' },
            ].map((pill) => {
              const active = activePreset === pill.id;
              return (
                <button
                  key={pill.id}
                  type="button"
                  onClick={() => setActivePreset(active ? 'SECTOR_THEME_ETFS' : pill.id)}
                  style={{
                    padding: '3px 8px',
                    borderRadius: '6px',
                    border: active ? `1px solid ${pill.col}` : `1px solid ${pill.col}44`,
                    background: active ? `${pill.col}28` : 'rgba(9, 13, 22, 0.72)',
                    color: pill.col,
                    fontFamily: 'monospace',
                    fontSize: '0.69rem',
                    fontWeight: 800,
                    cursor: 'pointer',
                  }}
                >
                  {pill.label}
                </button>
              );
            })}
            <button
              type="button"
              data-testid="rs-etf-stealth-btn"
              onClick={() => setEtfDivergenceFilter((d) => (d === 'STEALTH' ? 'ALL' : 'STEALTH'))}
              title="ETFs where SMA Breadth RS leads Price RS by >=18 pts (early accumulation before price breaks out)"
              style={{
                padding: '3px 8px',
                borderRadius: '6px',
                border: etfDivergenceFilter === 'STEALTH' ? '1px solid #10b981' : '1px solid rgba(16, 185, 129, 0.4)',
                background: etfDivergenceFilter === 'STEALTH' ? 'rgba(16, 185, 129, 0.28)' : 'rgba(9, 13, 22, 0.72)',
                color: '#6ee7b7',
                fontFamily: 'monospace',
                fontSize: '0.69rem',
                fontWeight: 800,
                cursor: 'pointer',
              }}
            >
              🟢 Stealth Accum ({etfRegimeCounts.STEALTH})
            </button>
            <button
              type="button"
              onClick={() => setEtfDivergenceFilter((d) => (d === 'HOLLOW' ? 'ALL' : 'HOLLOW'))}
              title="ETFs where Price RS leads SMA Breadth RS by >=18 pts (narrow rally warning)"
              style={{
                padding: '3px 8px',
                borderRadius: '6px',
                border: etfDivergenceFilter === 'HOLLOW' ? '1px solid #f43f5e' : '1px solid rgba(244, 63, 94, 0.4)',
                background: etfDivergenceFilter === 'HOLLOW' ? 'rgba(244, 63, 94, 0.28)' : 'rgba(9, 13, 22, 0.72)',
                color: '#fda4af',
                fontFamily: 'monospace',
                fontSize: '0.69rem',
                fontWeight: 800,
                cursor: 'pointer',
              }}
            >
              🔴 Hollow ({etfRegimeCounts.HOLLOW})
            </button>
            <button
              type="button"
              onClick={() => setEtfLifecycleFilter((s) => (s === 'LAGGING_WEAK' ? 'ALL' : 'LAGGING_WEAK'))}
              title="Show lagging / weak sector & theme ETFs"
              style={{
                padding: '3px 8px',
                borderRadius: '6px',
                border: etfLifecycleFilter === 'LAGGING_WEAK' ? '1px solid #fb7185' : '1px solid rgba(244, 63, 94, 0.35)',
                background: etfLifecycleFilter === 'LAGGING_WEAK' ? 'rgba(244, 63, 94, 0.28)' : 'rgba(9, 13, 22, 0.72)',
                color: '#fda4af',
                fontFamily: 'monospace',
                fontSize: '0.69rem',
                fontWeight: 800,
                cursor: 'pointer',
              }}
            >
              🧊 Lagging ({etfRegimeCounts.LAGGING})
            </button>
            <div style={{ display: 'inline-flex', alignItems: 'center', gap: '3px', padding: '1px 2px', borderRadius: '6px', background: 'rgba(6, 10, 18, 0.85)', border: '1px solid rgba(148, 163, 184, 0.22)' }}>
              {[
                { key: 'rs_alpha_score', label: 'RS Alpha' },
                { key: 'next_leader_score', label: '🎯 Next-Leader' },
                { key: 'breadth_velocity_5d', label: '⚡ 5D Velocity' },
                { key: 'etf_confluence_count', label: '🔗 Confluence' },
                { key: 'trend_strength_score', label: '🔥 Trend' },
              ].map((sOpt) => {
                const sAct = sortConfig.key === sOpt.key;
                return (
                  <button
                    key={sOpt.key}
                    type="button"
                    data-testid={`rs-etf-sort-${sOpt.key}`}
                    onClick={() => setSortConfig({ key: sOpt.key, direction: 'desc' })}
                    style={{
                      padding: '2px 6px',
                      borderRadius: '4px',
                      border: sAct ? '1px solid #38bdf8' : '1px solid transparent',
                      background: sAct ? 'rgba(56, 189, 248, 0.22)' : 'transparent',
                      color: sAct ? '#7dd3fc' : '#94a3b8',
                      fontFamily: 'monospace',
                      fontSize: '0.64rem',
                      fontWeight: sAct ? 800 : 600,
                      cursor: 'pointer',
                      whiteSpace: 'nowrap',
                    }}
                  >
                    {sOpt.label}
                  </button>
                );
              })}
            </div>
            <button
              type="button"
              data-testid="rs-etf-quadrant-toggle"
              onClick={() => setShowEtfQuadrantMap((v) => !v)}
              style={{
                padding: '3px 8px',
                borderRadius: '6px',
                border: showEtfQuadrantMap ? '1px solid #38bdf8' : '1px solid rgba(56, 189, 248, 0.42)',
                background: showEtfQuadrantMap ? 'rgba(56, 189, 248, 0.26)' : 'rgba(9, 13, 22, 0.72)',
                color: '#7dd3fc',
                fontFamily: 'monospace',
                fontSize: '0.65rem',
                fontWeight: 800,
                cursor: 'pointer',
                whiteSpace: 'nowrap',
              }}
            >
              🗺️ Quadrant Map
            </button>
            <button
              type="button"
              data-testid="rs-etf-telegram-btn"
              disabled={telegramStatus === 'sending'}
              onClick={sendEtfTelegramBrief}
              title="Send Bird's-Eye Sector/Theme Rotation + Top 3 Next-Day Brief to Telegram"
              style={{
                padding: '3px 8px',
                borderRadius: '6px',
                border:
                  telegramStatus === 'sent'
                    ? '1px solid #10b981'
                    : telegramStatus && telegramStatus !== 'sending'
                    ? '1px solid #f43f5e'
                    : '1px solid rgba(167, 139, 250, 0.45)',
                background:
                  telegramStatus === 'sent'
                    ? 'rgba(16, 185, 129, 0.24)'
                    : 'rgba(9, 13, 22, 0.72)',
                color:
                  telegramStatus === 'sent'
                    ? '#6ee7b7'
                    : telegramStatus && telegramStatus !== 'sending'
                    ? '#fda4af'
                    : '#ddd6fe',
                fontFamily: 'monospace',
                fontSize: '0.65rem',
                fontWeight: 800,
                cursor: telegramStatus === 'sending' ? 'wait' : 'pointer',
                whiteSpace: 'nowrap',
              }}
            >
              {telegramStatus === 'sending'
                ? 'Sending...'
                : telegramStatus === 'sent'
                ? '✅ Sent'
                : telegramStatus
                ? `⚠ ${String(telegramStatus).slice(0, 22)}`
                : '📨 Telegram Brief'}
            </button>
            <button
              type="button"
              onClick={() => setShowEtfRadar((v) => !v)}
              style={{
                padding: '3px 7px',
                borderRadius: '6px',
                border: '1px solid rgba(148, 163, 184, 0.28)',
                background: 'rgba(9, 13, 22, 0.72)',
                color: '#cbd5e1',
                fontFamily: 'monospace',
                fontSize: '0.65rem',
                fontWeight: 700,
                cursor: 'pointer',
              }}
            >
              {showEtfRadar ? '▲ Hide Radar' : '▼ Show Radar'}
            </button>
          </div>
        </div>
      )}

      {/* ===================================================================== */}
      {/* 3B-2. INTERACTIVE 2x2 PRICE RS vs BREADTH RS QUADRANT MAP (ETF ONLY)  */}
      {/* ===================================================================== */}
      {isEtfMode && showEtfQuadrantMap && (() => {
        const plotEtfs = (
          etfViewMode === 'SECTOR' || etfViewMode === 'THEME'
            ? sectorThemeEtfs.filter((r) => r.etf_group === etfViewMode)
            : sectorThemeEtfs.filter((r) => r.etf_group !== 'INDEX')
        ).map((r) => annotateEtfDivergence(r));
        const W = 820;
        const H = 340;
        const padL = 48;
        const padR = 26;
        const padT = 26;
        const padB = 34;
        const pW = W - padL - padR;
        const pH = H - padT - padB;
        const xOf = (val) => padL + (Math.max(0, Math.min(100, Number(val || 0))) / 100) * pW;
        const yOf = (val) => padT + pH - (Math.max(0, Math.min(100, Number(val || 0))) / 100) * pH;
        const midX = xOf(50);
        const midY = yOf(50);

        return (
          <div
            data-testid="rs-etf-quadrant-map"
            style={{
              position: 'relative',
              background: 'linear-gradient(160deg, rgba(7, 11, 20, 0.96), rgba(11, 17, 30, 0.96))',
              border: '1px solid rgba(56, 189, 248, 0.35)',
              borderRadius: '12px',
              padding: '0.7rem 0.9rem',
              fontFamily: 'monospace',
            }}
          >
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '8px', marginBottom: '6px' }}>
              <strong style={{ color: '#7dd3fc', fontSize: '0.76rem' }}>
                🗺️ 2×2 PRICE RS vs. SMA BREADTH RS QUADRANT MAP ({plotEtfs.length} ETFs)
              </strong>
              <span style={{ color: '#94a3b8', fontSize: '0.64rem' }}>
                X = Price RS Alpha · Y = SMA Breadth RS Alpha · Larger dot = Higher Cross-Engine Confluence · Click any dot → Stocks
              </span>
            </div>

            <div style={{ position: 'relative', width: '100%' }}>
              <svg viewBox={`0 0 ${W} ${H}`} width="100%" style={{ display: 'block', background: '#070b14', borderRadius: '9px', border: '1px solid rgba(148,163,184,0.18)' }}>
                {/* Subtle Quadrant Tints */}
                <rect x={midX} y={padT} width={W - padR - midX} height={midY - padT} fill="rgba(16, 185, 129, 0.06)" />
                <rect x={padL} y={padT} width={midX - padL} height={midY - padT} fill="rgba(56, 189, 248, 0.06)" />
                <rect x={midX} y={midY} width={W - padR - midX} height={H - padB - midY} fill="rgba(244, 63, 94, 0.05)" />
                <rect x={padL} y={midY} width={midX - padL} height={H - padB - midY} fill="rgba(100, 116, 139, 0.04)" />

                {/* Crosshair 50 / 50 */}
                <line x1={midX} y1={padT} x2={midX} y2={H - padB} stroke="rgba(148,163,184,0.35)" strokeWidth="1" strokeDasharray="4 3" />
                <line x1={padL} y1={midY} x2={W - padR} y2={midY} stroke="rgba(148,163,184,0.35)" strokeWidth="1" strokeDasharray="4 3" />
                <rect x={padL} y={padT} width={pW} height={pH} fill="none" stroke="rgba(148,163,184,0.22)" strokeWidth="1" />

                {/* Corner Watermarks */}
                <text x={W - padR - 8} y={padT + 15} textAnchor="end" fill="#34d399" fontSize="9.5" fontWeight="800" opacity="0.82">🚀 CONFIRMED LEADERS</text>
                <text x={padL + 8} y={padT + 15} textAnchor="start" fill="#38bdf8" fontSize="9.5" fontWeight="800" opacity="0.82">🟢 STEALTH ACCUM / EARLY EMERGING</text>
                <text x={W - padR - 8} y={H - padB - 7} textAnchor="end" fill="#fb7185" fontSize="9.5" fontWeight="800" opacity="0.82">🔴 HOLLOW / NARROW RALLY</text>
                <text x={padL + 8} y={H - padB - 7} textAnchor="start" fill="#94a3b8" fontSize="9.5" fontWeight="800" opacity="0.72">🧊 LAGGING / WASHOUT</text>

                {/* Axis Titles & Ticks */}
                {[0, 25, 50, 75, 100].map((v) => (
                  <g key={`qtick-${v}`}>
                    <text x={xOf(v)} y={H - padB + 14} textAnchor="middle" fill="#64748b" fontSize="8.5">{v}</text>
                    <text x={padL - 8} y={yOf(v) + 3} textAnchor="end" fill="#64748b" fontSize="8.5">{v}</text>
                  </g>
                ))}
                <text x={padL + pW / 2} y={H - 5} textAnchor="middle" fill="#cbd5e1" fontSize="9.5" fontWeight="700">Price RS Alpha (ETF vs SPY) →</text>
                <text x={14} y={padT + pH / 2} textAnchor="middle" fill="#cbd5e1" fontSize="9.5" fontWeight="700" transform={`rotate(-90 14 ${padT + pH / 2})`}>SMA Breadth RS Alpha →</text>

                {/* ETF Dots */}
                {plotEtfs.map((etf, idx) => {
                  const cx = xOf(etf.rs_alpha_score);
                  const cy = yOf(etf.breadth_alpha_score);
                  const conf = Number(etf.etf_confluence_count || 0);
                  const r = conf >= 6 ? 7.5 : conf >= 3 ? 6.2 : 5.0;
                  const col = etf.lifecycle_color || '#38bdf8';
                  const isHov = hoverQuadrantEtf?.ticker === etf.ticker;
                  const dyLbl = idx % 2 === 0 ? -9 : 14;
                  const anchor = cx > W - padR - 55 ? 'end' : 'middle';
                  return (
                    <g
                      key={etf.ticker}
                      style={{ cursor: 'pointer' }}
                      onMouseEnter={() => setHoverQuadrantEtf(etf)}
                      onMouseLeave={() => setHoverQuadrantEtf(null)}
                      onClick={() => handleDrillDownEtf(etf)}
                    >
                      <circle cx={cx} cy={cy} r={isHov ? r + 2.5 : r} fill={col} fillOpacity={isHov ? 1 : 0.82} stroke={isHov ? '#fff' : '#0b1220'} strokeWidth={isHov ? 2 : 1} />
                      <text x={cx} y={Math.max(padT + 10, Math.min(H - padB - 4, cy + dyLbl))} textAnchor={anchor} fill={isHov ? '#fff' : '#e2e8f0'} fontSize={isHov ? '10' : '8.3'} fontWeight="800">
                        {etf.ticker}
                      </text>
                    </g>
                  );
                })}
              </svg>

              {hoverQuadrantEtf && (
                <div
                  style={{
                    position: 'absolute',
                    top: '10px',
                    right: '12px',
                    width: '250px',
                    padding: '0.58rem 0.72rem',
                    borderRadius: '8px',
                    background: 'rgba(6, 10, 18, 0.96)',
                    border: `1px solid ${hoverQuadrantEtf.lifecycle_color || '#38bdf8'}`,
                    boxShadow: '0 10px 24px rgba(0,0,0,0.65)',
                    fontSize: '0.66rem',
                    color: '#e2e8f0',
                    pointerEvents: 'none',
                  }}
                >
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '3px' }}>
                    <strong style={{ color: hoverQuadrantEtf.lifecycle_color || '#38bdf8', fontSize: '0.78rem' }}>
                      {hoverQuadrantEtf.ticker} · {hoverQuadrantEtf.etf_label}
                    </strong>
                  </div>
                  <div style={{ color: '#cbd5e1', marginBottom: '3px' }}>{hoverQuadrantEtf.lifecycle_label}</div>
                  <div style={{ color: '#94a3b8' }}>
                    Price: <strong style={{ color: '#fff' }}>{hoverQuadrantEtf.rs_alpha_score}</strong> · Breadth: <strong style={{ color: '#fff' }}>{hoverQuadrantEtf.breadth_alpha_score}</strong> · 5D Δ: <strong style={{ color: (hoverQuadrantEtf.breadth_velocity_5d || 0) >= 0 ? '#6ee7b7' : '#fda4af' }}>{Number(hoverQuadrantEtf.breadth_velocity_5d || 0) >= 0 ? '+' : ''}{Number(hoverQuadrantEtf.breadth_velocity_5d || 0).toFixed(1)}%</strong>
                  </div>
                  {(hoverQuadrantEtf.top_drivers || []).length > 0 && (
                    <div style={{ color: '#7dd3fc', marginTop: '3px' }}>
                      Top Drivers: {(hoverQuadrantEtf.top_drivers || []).slice(0, 2).map((d) => `${d.ticker}(RS${d.rs_rating})`).join(', ')}
                    </div>
                  )}
                  <div style={{ color: '#fde68a', marginTop: '2px' }}>
                    Confluence: ⚡{hoverQuadrantEtf.confluence_summary?.opt_flow_count || 0} Opt · 🏛️{hoverQuadrantEtf.confluence_summary?.ict_aplus_count || 0} ICT · 🔥{hoverQuadrantEtf.confluence_summary?.squeeze_count || 0} Sqz
                  </div>
                </div>
              )}
            </div>
          </div>
        );
      })()}

      {/* ===================================================================== */}
      {/* 3C. 4-CARD SECTOR / THEME ROTATION LIFECYCLE RADAR (ETF MODE ONLY)    */}
      {/* ===================================================================== */}
      {isEtfMode && showEtfRadar && (
        <div
          data-testid="rs-etf-lifecycle-radar"
          style={{
            display: 'grid',
            gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))',
            gap: '8px',
          }}
        >
          {[
            {
              key: 'ACCELERATING_LEADER',
              title: '🚀 Accelerating Leaders',
              sub: 'Strong RS & momentum holding/expanding',
              color: '#10b981',
              metric: (e) => `${e.rs_alpha_score}P/${e.breadth_alpha_score}B`,
            },
            {
              key: 'EARLY_EMERGING',
              title: '🌱 Early Emerging Leaders',
              sub: 'Breadth leading/improving + turning higher',
              color: '#38bdf8',
              metric: (e) => `NL ${e.next_leader_score} · ${Number(e.rs_roc_4w || 0) >= 0 ? '+' : ''}${Number(e.rs_roc_4w || 0).toFixed(1)}%`,
            },
            {
              key: 'NEXT_RALLY_WATCH',
              title: '🎯 Next Possible Rally Leaders',
              sub: 'High breadth thrust while price bases',
              color: '#c084fc',
              metric: (e) => `NL ${e.next_leader_score} · 20d:${Math.round(e.breadth_pct_20 || 0)}%`,
            },
            {
              key: 'TIRING_LEADER',
              title: '😮‍💨 Tiring / Exhausting',
              sub: 'Prior strength fading on 4W RS & breadth',
              color: '#f59e0b',
              metric: (e) => `4W ${Number(e.rs_roc_4w || 0).toFixed(1)}%`,
            },
          ].map((card) => {
            const list = etfLifecycleBuckets[card.key] || [];
            const isCardAct = etfLifecycleFilter === card.key;
            return (
              <div
                key={card.key}
                style={{
                  background: isCardAct
                    ? `linear-gradient(155deg, ${card.color}22, rgba(9, 13, 22, 0.96))`
                    : 'rgba(11, 17, 30, 0.92)',
                  borderTop: `3px solid ${card.color}`,
                  borderRight: isCardAct ? `1.5px solid ${card.color}` : `1px solid ${card.color}44`,
                  borderBottom: isCardAct ? `1.5px solid ${card.color}` : `1px solid ${card.color}44`,
                  borderLeft: isCardAct ? `1.5px solid ${card.color}` : `1px solid ${card.color}44`,
                  borderRadius: '10px',
                  padding: '0.62rem 0.78rem',
                  display: 'flex',
                  flexDirection: 'column',
                  gap: '7px',
                  fontFamily: 'monospace',
                }}
              >
                <button
                  type="button"
                  data-testid={`rs-lifecycle-card-${card.key}`}
                  onClick={() => setEtfLifecycleFilter((prev) => (prev === card.key ? 'ALL' : card.key))}
                  style={{
                    background: 'transparent',
                    border: 'none',
                    padding: 0,
                    cursor: 'pointer',
                    textAlign: 'left',
                    display: 'flex',
                    flexDirection: 'column',
                    gap: '2px',
                  }}
                >
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', width: '100%' }}>
                    <strong style={{ color: card.color, fontSize: '0.74rem' }}>{card.title}</strong>
                    <span
                      style={{
                        fontSize: '0.66rem',
                        fontWeight: 900,
                        padding: '1px 6px',
                        borderRadius: '999px',
                        background: `${card.color}24`,
                        color: card.color,
                      }}
                    >
                      {list.length}
                    </span>
                  </div>
                  <span style={{ fontSize: '0.61rem', color: '#94a3b8' }}>
                    {card.sub}{isCardAct ? ' · (Filtered — click to clear)' : ' · (Click to filter)'}
                  </span>
                </button>

                <div style={{ display: 'flex', flexWrap: 'wrap', gap: '5px' }}>
                  {list.length === 0 ? (
                    <span style={{ fontSize: '0.64rem', color: '#64748b' }}>None in current group filter</span>
                  ) : (
                    list.map((etf) => (
                      <button
                        key={etf.ticker}
                        type="button"
                        onClick={() => handleDrillDownEtf(etf)}
                        title={`${etf.ticker} (${etf.etf_label}) — ${etf.lifecycle_reason || ''}${(etf.top_drivers || []).length ? ` • Top Drivers: ${(etf.top_drivers || []).slice(0, 2).map((d) => d.ticker).join(', ')}` : ''} • Click to view constituent stocks`}
                        style={{
                          display: 'inline-flex',
                          alignItems: 'center',
                          gap: '4px',
                          padding: '3px 6px',
                          borderRadius: '6px',
                          border: `1px solid ${card.color}55`,
                          background: 'rgba(6, 10, 18, 0.85)',
                          color: '#f8fafc',
                          fontSize: '0.65rem',
                          fontFamily: 'monospace',
                          cursor: 'pointer',
                        }}
                      >
                        <strong style={{ color: card.color }}>{etf.ticker}</strong>
                        <span style={{ color: '#94a3b8', fontSize: '0.59rem' }}>{card.metric(etf)}</span>
                        {(card.key === 'EARLY_EMERGING' || card.key === 'NEXT_RALLY_WATCH') && Number(etf.breadth_velocity_5d || 0) >= 3 && (
                          <span style={{ color: '#6ee7b7', fontSize: '0.55rem', fontWeight: 800 }}>
                            Δ+{Number(etf.breadth_velocity_5d).toFixed(0)}%
                          </span>
                        )}
                      </button>
                    ))
                  )}
                </div>
              </div>
            );
          })}
        </div>
      )}

      {/* ===================================================================== */}
      {/* 4. MAIN WORKSPACE: FULL TABLE OR SPLIT-SCREEN TABLE + LIVE RS CHART   */}
      {/* ===================================================================== */}
      <div
        style={{
          display: 'grid',
          gridTemplateColumns: splitView ? 'minmax(0, 1.15fr) minmax(480px, 0.95fr)' : 'minmax(0, 1fr)',
          gap: '1rem',
          alignItems: 'start',
        }}
      >
        {/* LEFT: High-Density Institutional RS Line Table */}
        <div
          style={{
            background: 'rgba(9, 13, 22, 0.92)',
            border: '1px solid rgba(148, 163, 184, 0.16)',
            borderRadius: '12px',
            overflow: 'hidden',
          }}
        >
          {/* Pagination & Sort Info Strip */}
          <div
            style={{
              display: 'flex',
              justifyContent: 'space-between',
              alignItems: 'center',
              flexWrap: 'wrap',
              gap: '0.5rem',
              padding: '0.55rem 0.9rem',
              background: 'rgba(15, 23, 42, 0.95)',
              borderBottom: '1px solid rgba(148, 163, 184, 0.14)',
              fontFamily: 'monospace',
              fontSize: '0.72rem',
            }}
          >
            <div style={{ color: '#94a3b8' }}>
              Showing{' '}
              <strong style={{ color: '#fff' }}>
                {filteredAndSortedData.length === 0 ? 0 : (currentPage - 1) * pageSize + 1}–
                {Math.min(currentPage * pageSize, filteredAndSortedData.length)}
              </strong>{' '}
              of <strong style={{ color: '#38bdf8' }}>{filteredAndSortedData.length.toLocaleString()}</strong> RS leaders
              <span style={{ color: '#64748b', marginLeft: '8px' }}>
                (Click any column header to sort)
              </span>
            </div>

            <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
              <span style={{ color: '#64748b' }}>Rows:</span>
              {[50, 75, 150, 300].map((sz) => (
                <button
                  key={sz}
                  type="button"
                  onClick={() => setPageSize(sz)}
                  style={{
                    padding: '2px 6px',
                    borderRadius: '4px',
                    border: pageSize === sz ? '1px solid #38bdf8' : '1px solid rgba(148,163,184,0.2)',
                    background: pageSize === sz ? 'rgba(56, 189, 248, 0.18)' : 'transparent',
                    color: pageSize === sz ? '#38bdf8' : '#94a3b8',
                    fontFamily: 'monospace',
                    fontSize: '0.69rem',
                    cursor: 'pointer',
                  }}
                >
                  {sz}
                </button>
              ))}
              <div style={{ display: 'flex', alignItems: 'center', gap: '4px', marginLeft: '6px' }}>
                <button
                  type="button"
                  disabled={currentPage <= 1}
                  onClick={() => setCurrentPage((p) => Math.max(1, p - 1))}
                  style={{
                    padding: '2px 8px',
                    borderRadius: '4px',
                    border: '1px solid rgba(148,163,184,0.25)',
                    background: 'rgba(15, 23, 42, 0.8)',
                    color: currentPage <= 1 ? '#475569' : '#e2e8f0',
                    cursor: currentPage <= 1 ? 'not-allowed' : 'pointer',
                    fontFamily: 'monospace',
                  }}
                >
                  ◀ Prev
                </button>
                <span style={{ color: '#cbd5e1', padding: '0 4px' }}>
                  Page {currentPage}/{totalPages}
                </span>
                <button
                  type="button"
                  disabled={currentPage >= totalPages}
                  onClick={() => setCurrentPage((p) => Math.min(totalPages, p + 1))}
                  style={{
                    padding: '2px 8px',
                    borderRadius: '4px',
                    border: '1px solid rgba(148,163,184,0.25)',
                    background: 'rgba(15, 23, 42, 0.8)',
                    color: currentPage >= totalPages ? '#475569' : '#e2e8f0',
                    cursor: currentPage >= totalPages ? 'not-allowed' : 'pointer',
                    fontFamily: 'monospace',
                  }}
                >
                  Next ▶
                </button>
              </div>
            </div>
          </div>

          {/* Table Quick-Navigation Bar (Horizontal Scroll, Column Jump & Top) */}
          <div
            data-testid="rs-table-nav-bar"
            style={{
              display: 'flex',
              justifyContent: 'space-between',
              alignItems: 'center',
              flexWrap: 'wrap',
              gap: '0.45rem',
              padding: '0.4rem 0.9rem',
              background: '#0b1220',
              borderBottom: '1px solid rgba(56, 189, 248, 0.16)',
              fontFamily: 'monospace',
              fontSize: '0.68rem',
            }}
          >
            <div style={{ display: 'flex', alignItems: 'center', gap: '6px', flexWrap: 'wrap' }}>
              <button
                type="button"
                className="rs-nav-btn"
                disabled={!canScrollLeft}
                onClick={() => scrollTableHoriz(-420)}
                title="Scroll table left"
              >
                ◀ Scroll Left
              </button>
              <button
                type="button"
                className="rs-nav-btn"
                disabled={!canScrollRight}
                onClick={() => scrollTableHoriz(420)}
                title="Scroll table right"
              >
                Scroll Right ▶
              </button>
              <span style={{ color: '#475569', margin: '0 2px' }}>|</span>
              <span style={{ color: '#64748b' }}>Jump:</span>
              {[
                { id: 'rs_alpha_score', label: 'RS Ratings' },
                { id: 'dist_to_pivot_pct', label: 'Buy Pt & Trend' },
                { id: 'avg_daily_vol_50d', label: 'Volume & MCap' },
                { id: 'adr_pct', label: 'ADR & Earn' },
              ].map((grp) => (
                <button
                  key={grp.id}
                  type="button"
                  className="rs-nav-btn"
                  data-testid={`rs-jump-${grp.id}`}
                  onClick={() => scrollToColumnKey(grp.id)}
                >
                  {grp.label}
                </button>
              ))}
            </div>
            <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
              <button
                type="button"
                className="rs-nav-btn"
                data-testid="rs-scroll-top-btn"
                onClick={scrollTableTop}
                style={{
                  borderColor: isScrolledDown ? 'rgba(56, 189, 248, 0.7)' : 'rgba(148, 163, 184, 0.25)',
                  color: isScrolledDown ? '#38bdf8' : '#94a3b8',
                  background: isScrolledDown ? 'rgba(56, 189, 248, 0.14)' : 'rgba(15, 23, 42, 0.9)',
                }}
              >
                ↑ Top
              </button>
              <span style={{ color: '#64748b', fontSize: '0.66rem', whiteSpace: 'nowrap' }}>
                📌 Frozen: Ticker &amp; Headers
              </span>
            </div>
          </div>

          <div
            ref={tableScrollRef}
            data-testid="rs-table-scroll-container"
            className="rs-table-scroll"
            onScroll={handleTableScroll}
            style={{ maxHeight: splitView ? '760px' : 'calc(100vh - 210px)', minHeight: '420px' }}
          >
            <table className="rs-table" data-testid="rs-scanner-table">
              <thead>
                <tr>
                  <th
                    className="rs-sticky-col-1"
                    style={{
                      padding: '10px 8px',
                      color: '#94a3b8',
                      fontSize: '0.72rem',
                    }}
                  >
                    ★
                  </th>
                  <SortHeader label="Ticker / Stage" sortKey="ticker" className="rs-sticky-col-2" />
                  <th
                    style={{
                      padding: '10px 8px',
                      color: '#94a3b8',
                      fontSize: '0.72rem',
                      fontFamily: 'monospace',
                    }}
                  >
                    CHART / FULL
                  </th>
                  <SortHeader
                    label="RS Alpha"
                    sortKey="rs_alpha_score"
                    dataColGroup="rs_alpha_score"
                    title="Composite RS Alpha Score (0-99) combining IBD RS Rating, 52W RS Proximity, Blue Dot Lead, Mansfield RS & Base Quality"
                  />
                  <SortHeader
                    label="Trend Meter"
                    sortKey="trend_strength_score"
                    title="Multi-Factor Institutional Trend Strength Meter (0-99): Moving Average Stack (21EMA > 50SMA > 200SMA), MA Slope, 52W High Proximity & RS Confirmation"
                  />
                  <SortHeader
                    label="IBD RS Rating"
                    sortKey="rs_rating"
                    title="Official William O'Neil 1-Year Weighted Relative Strength Percentile (1-99)"
                  />
                  <SortHeader
                    label="RS Pivot & Blue Dot"
                    sortKey="blue_dot_lead_pct"
                    title="RS Blue Dot Pivot (RS Line at 52W High before Price) and Multi-Timeframe RS High Status"
                  />
                  <SortHeader
                    label="RS vs SPY / QQQ"
                    sortKey="rs_vs_high"
                    title="RS Line Proximity (%) to 52-Week RS Peak vs S&P 500 (SPY) and Nasdaq-100 (QQQ)"
                  />
                  <SortHeader
                    label="Mansfield RS"
                    sortKey="mansfield_rs"
                    title="Stan Weinstein Mansfield RS vs 52-Week SMA Zero-Line & 5-Week Acceleration Slope"
                  />
                  <SortHeader
                    label="MarketSurge Buy Pt"
                    sortKey="dist_to_pivot_pct"
                    dataColGroup="dist_to_pivot_pct"
                    title="Detected Base Pattern, Official MarketSurge Buy Point ($), 5% Buy Zone, and Live % Distance to Pivot"
                  />
                  <SortHeader
                    label="RS Line Trend"
                    sortKey="rs_trend_score"
                    title="Trend of the RS Line itself: RS MA Stack (4W/10W/40W), 13W R² Smoothness, Velocity Acceleration, HH/HL Structure & DTL Breakouts"
                  />
                  <th
                    style={{
                      padding: '10px 8px',
                      color: '#94a3b8',
                      fontSize: '0.72rem',
                      fontFamily: 'monospace',
                    }}
                  >
                    52W RS LINE
                  </th>
                  <SortHeader
                    label="Daily Vol (50D)"
                    sortKey="avg_daily_vol_50d"
                    dataColGroup="avg_daily_vol_50d"
                    title="50-Day Average Daily Trading Volume (Shares/Day), Today's Daily Volume, and Daily RVOL vs 50D Avg"
                  />
                  <SortHeader
                    label="Dollar Vol / MCap"
                    sortKey="dollar_vol_m"
                    title="50-Day Average Daily Dollar Volume ($M/day) and Market Capitalization"
                  />
                  <SortHeader
                    label="ADR% / Tier"
                    sortKey="adr_pct"
                    dataColGroup="adr_pct"
                    title="Average Daily Range % and Ross Haber Position Sizing Personality"
                  />
                  <SortHeader label="Zacks / Earn" sortKey="zacks_rank" />
                </tr>
              </thead>
              <tbody>
                {paginatedData.map((item) => {
                  const isSaved = watchlist.some((w) => w.ticker === item.ticker);
                  const isSelectedInSplit = splitView && selectedTicker === item.ticker;

                  let rsColor = '#ef4444';
                  if (item.rs_rating >= 90) rsColor = '#10b981';
                  else if (item.rs_rating >= 80) rsColor = '#38bdf8';
                  else if (item.rs_rating >= 65) rsColor = '#f59e0b';

                  const alphaScore = item.rs_alpha_score || item.rs_rating;
                  const distPivot = Number(item.dist_to_pivot_pct ?? 0);
                  const inBuyZone = distPivot >= 0 && distPivot <= 5.0;
                  const nearPivot = distPivot >= -4.0 && distPivot < 0;

                  let earnColor = '#64748b';
                  let earnText = '—';
                  if (item.earnings_days !== 999 && item.earnings_days !== undefined) {
                    earnText = `${item.earnings_days}d`;
                    if (item.earnings_days <= 7) earnColor = '#ef4444';
                    else if (item.earnings_days <= 14) earnColor = '#f59e0b';
                    else earnColor = '#10b981';
                  }

                  const liveAlert = liveAlertMap[item.ticker];
                  const rowFlashClass = liveAlert?.is_flashing
                    ? liveAlert.state === 'BREAKING_NOW'
                      ? 'rs-row-flash-breakout'
                      : 'rs-row-flash-approaching'
                    : '';

                  return (
                    <tr
                      key={item.ticker}
                      className={`${rowFlashClass} ${isSelectedInSplit ? 'rs-row-selected' : ''}`.trim()}
                      onClick={() => {
                        if (splitView) setSelectedTicker(item.ticker);
                      }}
                    >
                      {/* 1. Watchlist Star */}
                      <td
                        className="rs-sticky-col-1"
                        style={{
                          padding: '10px 8px',
                          cursor: 'pointer',
                          color: isSaved ? '#fbbf24' : '#475569',
                        }}
                        onClick={(e) => {
                          e.stopPropagation();
                          toggleWatchlist(item);
                        }}
                      >
                        <Star size={15} fill={isSaved ? '#fbbf24' : 'none'} />
                      </td>

                      {/* 2. Ticker, Price & Stage */}
                      <TickerCell
                        item={item}
                        liveAlert={liveAlert}
                        onDrillDownEtf={handleDrillDownEtf}
                        groupRankInfo={
                          !item.is_etf
                            ? {
                                sec: groupRankMap.sectorRank[item.sector],
                                th: (Array.isArray(item.themes) && item.themes.length
                                  ? groupRankMap.themeRank[item.themes[0]]
                                  : groupRankMap.themeRank[item.theme]),
                              }
                            : null
                        }
                        onClick={onTickerClick}
                        onInspectChart={(sym) => {
                          setSelectedTicker(sym);
                          setActiveModalTicker(sym);
                        }}
                      />

                      {/* 3. Chart & Full Chart Action Buttons */}
                      <td style={{ padding: '10px 8px', whiteSpace: 'nowrap' }}>
                        <div style={{ display: 'inline-flex', alignItems: 'center', gap: '4px' }}>
                          <button
                            type="button"
                            onClick={(e) => {
                              e.stopPropagation();
                              setSelectedTicker(item.ticker);
                              setModalFullscreen(false);
                              setActiveModalTicker(item.ticker);
                            }}
                            title={`Open Interactive 4-Pane RS & MarketSurge Chart for ${item.ticker}`}
                            style={{
                              background: 'rgba(56, 189, 248, 0.15)',
                              border: '1px solid rgba(56, 189, 248, 0.45)',
                              color: '#38bdf8',
                              borderRadius: '5px',
                              padding: '3px 7px',
                              cursor: 'pointer',
                              display: 'inline-flex',
                              alignItems: 'center',
                              gap: '4px',
                              fontSize: '0.72rem',
                              fontFamily: 'monospace',
                              fontWeight: 700,
                            }}
                          >
                            <BarChart2 size={12} /> Chart
                          </button>
                          <button
                            type="button"
                            onClick={(e) => {
                              e.stopPropagation();
                              if (typeof onOpenDeepChart === 'function') {
                                onOpenDeepChart(item.ticker, true);
                              } else {
                                setSelectedTicker(item.ticker);
                                setModalFullscreen(true);
                                setActiveModalTicker(item.ticker);
                              }
                            }}
                            title={`Launch Full-Screen Institutional Chart for ${item.ticker}`}
                            style={{
                              background: 'rgba(0, 230, 118, 0.14)',
                              border: '1px solid rgba(0, 230, 118, 0.45)',
                              color: '#00E676',
                              borderRadius: '5px',
                              padding: '3px 6px',
                              cursor: 'pointer',
                              display: 'inline-flex',
                              alignItems: 'center',
                              gap: '3px',
                              fontSize: '0.7rem',
                              fontFamily: 'monospace',
                              fontWeight: 800,
                            }}
                          >
                            <Maximize2 size={11} /> Full
                          </button>
                        </div>
                      </td>

                      {/* 4. Composite RS Alpha Score */}
                      <td style={{ padding: '10px 8px', fontFamily: 'monospace' }}>
                        <span
                          style={{
                            display: 'inline-flex',
                            alignItems: 'center',
                            justifyContent: 'center',
                            minWidth: '34px',
                            padding: '2px 7px',
                            borderRadius: '6px',
                            fontWeight: 900,
                            fontSize: '0.8rem',
                            background:
                              alphaScore >= 90
                                ? 'rgba(0, 230, 118, 0.18)'
                                : alphaScore >= 80
                                ? 'rgba(56, 189, 248, 0.18)'
                                : 'rgba(245, 158, 11, 0.16)',
                            border:
                              alphaScore >= 90
                                ? '1px solid rgba(0, 230, 118, 0.5)'
                                : alphaScore >= 80
                                ? '1px solid rgba(56, 189, 248, 0.45)'
                                : '1px solid rgba(245, 158, 11, 0.4)',
                            color:
                              alphaScore >= 90
                                ? '#00E676'
                                : alphaScore >= 80
                                ? '#38bdf8'
                                : '#fbbf24',
                          }}
                        >
                          {alphaScore}
                        </span>
                      </td>

                      {/* 4B. Multi-Factor Trend Strength Meter (5-Bar Gauge + Score + MA Stack) */}
                      <td style={{ padding: '10px 8px', fontFamily: 'monospace', whiteSpace: 'nowrap' }}>
                        {(() => {
                          const tScore = Number(item.trend_strength_score ?? 50);
                          const tBars =
                            item.trend_meter_bars ||
                            (tScore >= 85 ? 5 : tScore >= 70 ? 4 : tScore >= 55 ? 3 : tScore >= 38 ? 2 : 1);
                          const tColor =
                            item.trend_meter_color ||
                            (tScore >= 85
                              ? '#00E676'
                              : tScore >= 70
                              ? '#10b981'
                              : tScore >= 55
                              ? '#38bdf8'
                              : tScore >= 38
                              ? '#f59e0b'
                              : '#ef4444');
                          const tLabel =
                            item.trend_meter_label ||
                            (tScore >= 85
                              ? 'POWER UPTREND'
                              : tScore >= 70
                              ? 'STRONG UPTREND'
                              : tScore >= 55
                              ? 'DEVELOPING'
                              : tScore >= 38
                              ? 'CONSOLIDATING'
                              : 'WEAK / LAGGING');
                          const dist50 = Number(item.dist_50sma_pct ?? 0);
                          return (
                            <div style={{ display: 'flex', flexDirection: 'column', gap: '3px' }}>
                              {/* Top Row: 5-Segment Power Bar + Numeric Score + Regime Badge */}
                              <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
                                <div
                                  title={`Trend Strength Score: ${tScore}/99 (${tLabel})`}
                                  style={{ display: 'inline-flex', alignItems: 'flex-end', gap: '2px', height: '13px' }}
                                >
                                  {[1, 2, 3, 4, 5].map((barIdx) => {
                                    const activeBar = barIdx <= tBars;
                                    const barHeights = ['5px', '7px', '9px', '11px', '13px'];
                                    return (
                                      <span
                                        key={barIdx}
                                        style={{
                                          width: '4px',
                                          height: barHeights[barIdx - 1],
                                          borderRadius: '1.5px',
                                          background: activeBar ? tColor : 'rgba(148, 163, 184, 0.18)',
                                          boxShadow: activeBar && tScore >= 85 ? `0 0 5px ${tColor}80` : 'none',
                                        }}
                                      />
                                    );
                                  })}
                                </div>
                                <span style={{ color: tColor, fontWeight: 900, fontSize: '0.82rem' }}>{tScore}</span>
                                <span
                                  style={{
                                    fontSize: '0.62rem',
                                    fontWeight: 800,
                                    padding: '1px 5px',
                                    borderRadius: '4px',
                                    background: `${tColor}1a`,
                                    border: `1px solid ${tColor}55`,
                                    color: tColor,
                                  }}
                                >
                                  {tScore >= 85 ? '🔥 ' : ''}
                                  {tLabel}
                                </span>
                              </div>
                              {/* Bottom Row: Moving Average Alignment Pills (21E / 50S / 200S) + 50SMA Extension */}
                              <div style={{ display: 'flex', alignItems: 'center', gap: '4px', fontSize: '0.62rem' }}>
                                {[
                                  { k: '21E', ok: item.above_21d !== false },
                                  { k: '50S', ok: item.above_50d !== false },
                                  { k: '200S', ok: item.above_200d !== false },
                                ].map((ma) => (
                                  <span
                                    key={ma.k}
                                    title={ma.ok ? `Price Above ${ma.k}` : `Price Below ${ma.k}`}
                                    style={{
                                      padding: '0px 3.5px',
                                      borderRadius: '3px',
                                      fontWeight: 700,
                                      background: ma.ok ? 'rgba(16, 185, 129, 0.14)' : 'rgba(239, 68, 68, 0.12)',
                                      color: ma.ok ? '#10b981' : '#f87171',
                                      border: ma.ok
                                        ? '1px solid rgba(16, 185, 129, 0.3)'
                                        : '1px solid rgba(239, 68, 68, 0.25)',
                                    }}
                                  >
                                    {ma.k}
                                  </span>
                                ))}
                                <span style={{ color: '#94a3b8', marginLeft: '2px' }}>
                                  50d:{' '}
                                  <strong style={{ color: dist50 >= 0 ? '#cbd5e1' : '#f87171' }}>
                                    {dist50 >= 0 ? `+${dist50.toFixed(1)}%` : `${dist50.toFixed(1)}%`}
                                  </strong>
                                </span>
                              </div>
                            </div>
                          );
                        })()}
                      </td>

                      {/* 5. Official IBD RS Rating + 1Y Weighted Perf */}
                      <td style={{ padding: '10px 8px', fontFamily: 'monospace' }}>
                        <div style={{ display: 'flex', flexDirection: 'column', gap: '3px' }}>
                          <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
                            <span style={{ color: rsColor, fontWeight: 900, fontSize: '0.88rem', width: '22px' }}>
                              {item.rs_rating}
                            </span>
                            <div
                              style={{
                                width: '48px',
                                height: '5px',
                                background: '#1e293b',
                                borderRadius: '3px',
                                overflow: 'hidden',
                              }}
                            >
                              <div
                                style={{
                                  width: `${item.rs_rating}%`,
                                  height: '100%',
                                  background: rsColor,
                                }}
                              />
                            </div>
                          </div>
                          <span style={{ fontSize: '0.66rem', color: '#94a3b8' }}>
                            1Y Wtd:{' '}
                            <strong
                              style={{
                                color: (item.ibd_perf || 0) >= 0 ? '#10b981' : '#f87171',
                              }}
                            >
                              {(item.ibd_perf || 0) >= 0 ? '+' : ''}
                              {((item.ibd_perf || 0) * 100).toFixed(0)}%
                            </strong>
                          </span>
                        </div>
                      </td>

                      {/* 6. RS Pivot & Blue Dot Status */}
                      <td style={{ padding: '10px 8px', fontFamily: 'monospace', whiteSpace: 'nowrap' }}>
                        {item.is_blue_dot ? (
                          <div style={{ display: 'flex', flexDirection: 'column', gap: '2px' }}>
                            <span
                              style={{
                                color: '#00E676',
                                background: 'rgba(0, 230, 118, 0.15)',
                                border: '1px solid rgba(0, 230, 118, 0.55)',
                                padding: '2px 7px',
                                borderRadius: '10px',
                                fontSize: '0.71rem',
                                fontWeight: 800,
                                display: 'inline-flex',
                                alignItems: 'center',
                                gap: '4px',
                              }}
                            >
                              🔵 Blue Dot{' '}
                              {item.blue_dot_days_ago === 0
                                ? '⚡ TODAY'
                                : `${item.blue_dot_days_ago}d ago`}
                            </span>
                            <span style={{ fontSize: '0.66rem', color: '#38bdf8' }}>
                              +{item.blue_dot_lead_pct}% room to 52W High
                            </span>
                          </div>
                        ) : (
                          <div style={{ display: 'flex', flexDirection: 'column', gap: '2px' }}>
                            {item.rs_badge === '12M RS High' && (
                              <span
                                style={{
                                  color: '#10b981',
                                  fontSize: '0.73rem',
                                  fontWeight: 800,
                                  display: 'inline-flex',
                                  alignItems: 'center',
                                  gap: '4px',
                                }}
                              >
                                <Star size={12} fill="#10b981" /> 12M RS High
                              </span>
                            )}
                            {item.rs_badge === '6M RS High' && (
                              <span
                                style={{
                                  color: '#34d399',
                                  fontSize: '0.73rem',
                                  fontWeight: 700,
                                  display: 'inline-flex',
                                  alignItems: 'center',
                                  gap: '4px',
                                }}
                              >
                                <Star size={12} /> 6M RS High
                              </span>
                            )}
                            {item.rs_badge === '3M RS High' && (
                              <span
                                style={{
                                  color: '#f59e0b',
                                  fontSize: '0.72rem',
                                  fontWeight: 700,
                                  display: 'inline-flex',
                                  alignItems: 'center',
                                  gap: '3px',
                                }}
                              >
                                <ChevronUp size={13} /> 3M RS High
                              </span>
                            )}
                            {item.rs_badge === '1M RS High' && (
                              <span
                                style={{
                                  color: '#fbbf24',
                                  fontSize: '0.72rem',
                                  display: 'inline-flex',
                                  alignItems: 'center',
                                  gap: '3px',
                                }}
                              >
                                <ChevronUp size={13} /> 1M RS High
                              </span>
                            )}
                            {item.rs_badge === 'None' && (
                              <span style={{ color: '#64748b', fontSize: '0.7rem' }}>Base Forming</span>
                            )}
                          </div>
                        )}
                      </td>

                      {/* 7. Dual Benchmark RS vs 52W High (SPY & QQQ) */}
                      <td style={{ padding: '10px 8px', fontFamily: 'monospace', whiteSpace: 'nowrap' }}>
                        <div style={{ display: 'flex', flexDirection: 'column', gap: '3px', fontSize: '0.71rem' }}>
                          <div style={{ display: 'flex', alignItems: 'center', gap: '5px' }}>
                            <span style={{ color: '#94a3b8', width: '28px' }}>SPY:</span>
                            <strong
                              style={{
                                color: (item.rs_vs_high || 0) >= 98 ? '#00E676' : '#e2e8f0',
                              }}
                            >
                              {Number(item.rs_vs_high || 0).toFixed(1)}%
                            </strong>
                          </div>
                          <div style={{ display: 'flex', alignItems: 'center', gap: '5px' }}>
                            <span style={{ color: '#64748b', width: '28px' }}>QQQ:</span>
                            <strong
                              style={{
                                color: (item.rs_qqq_vs_high || 0) >= 98 ? '#38bdf8' : '#94a3b8',
                              }}
                            >
                              {Number(item.rs_qqq_vs_high || 0).toFixed(1)}%
                            </strong>
                          </div>
                        </div>
                      </td>

                      {/* 8. Mansfield RS & 5W Slope */}
                      <td style={{ padding: '10px 8px', fontFamily: 'monospace', whiteSpace: 'nowrap' }}>
                        <div style={{ display: 'flex', flexDirection: 'column', gap: '2px' }}>
                          <span
                            style={{
                              color: item.mansfield_rs >= 0 ? '#10b981' : '#ef4444',
                              fontWeight: 800,
                              fontSize: '0.78rem',
                            }}
                          >
                            {item.mansfield_rs >= 0
                              ? `+${item.mansfield_rs?.toFixed(1)}%`
                              : `${item.mansfield_rs?.toFixed(1)}%`}
                          </span>
                          <span
                            style={{
                              fontSize: '0.67rem',
                              color: item.mansfield_slope > 0 ? '#34d399' : '#f43f5e',
                            }}
                          >
                            5W Slope: {item.mansfield_slope > 0 ? `+${item.mansfield_slope}` : item.mansfield_slope}
                          </span>
                        </div>
                      </td>

                      {/* 9. MarketSurge Pattern & Official Buy Point */}
                      <td style={{ padding: '10px 8px', fontFamily: 'monospace', whiteSpace: 'nowrap' }}>
                        <div style={{ display: 'flex', flexDirection: 'column', gap: '3px' }}>
                          <div style={{ display: 'flex', alignItems: 'center', gap: '5px' }}>
                            {item.pattern_status === 'c_and_h' ? (
                              <span
                                style={{
                                  color: '#c084fc',
                                  padding: '1px 6px',
                                  background: 'rgba(192, 132, 252, 0.16)',
                                  border: '1px solid rgba(192, 132, 252, 0.45)',
                                  borderRadius: '6px',
                                  fontSize: '0.68rem',
                                  fontWeight: 800,
                                }}
                              >
                                ☕ Cup &amp; Handle ({item.pattern_score})
                              </span>
                            ) : item.pattern_status === 'cup' ? (
                              <span
                                style={{
                                  color: '#f59e0b',
                                  padding: '1px 6px',
                                  background: 'rgba(245, 158, 11, 0.15)',
                                  border: '1px solid rgba(245, 158, 11, 0.4)',
                                  borderRadius: '6px',
                                  fontSize: '0.68rem',
                                  fontWeight: 700,
                                }}
                              >
                                ◡ Cup Base ({item.pattern_score})
                              </span>
                            ) : (
                              <span
                                style={{
                                  color: '#94a3b8',
                                  fontSize: '0.68rem',
                                }}
                              >
                                🎯 52W Pivot
                              </span>
                            )}
                          </div>
                          {item.buy_point > 0 && (
                            <div style={{ display: 'flex', alignItems: 'center', gap: '5px', fontSize: '0.7rem' }}>
                              <span style={{ color: '#cbd5e1' }}>
                                Buy Pt: <strong style={{ color: '#10b981' }}>${Number(item.buy_point).toFixed(2)}</strong>
                              </span>
                              <span
                                style={{
                                  padding: '0px 5px',
                                  borderRadius: '4px',
                                  fontSize: '0.65rem',
                                  fontWeight: 800,
                                  background: inBuyZone
                                    ? 'rgba(16, 185, 129, 0.2)'
                                    : nearPivot
                                    ? 'rgba(56, 189, 248, 0.18)'
                                    : 'rgba(148, 163, 184, 0.12)',
                                  color: inBuyZone
                                    ? '#10b981'
                                    : nearPivot
                                    ? '#38bdf8'
                                    : '#94a3b8',
                                }}
                              >
                                {distPivot >= 0 ? '+' : ''}
                                {distPivot.toFixed(1)}%
                              </span>
                            </div>
                          )}
                        </div>
                      </td>

                      {/* 9b. RS Line Trend (MA Stack, R², Acceleration & DTL Breakout) */}
                      <td data-testid="rs-trend-cell" style={{ padding: '10px 8px', fontFamily: 'monospace', whiteSpace: 'nowrap' }}>
                        {(() => {
                          const rtScore = Number(item.rs_trend_score ?? 50);
                          const rtColor = item.rs_trend_color || '#94a3b8';
                          const rtLabel = item.rs_trend_label || '➖ RS Basing';
                          const accelTxt =
                            item.rs_accel_state === 'ACCELERATING'
                              ? '▲▲ Accel'
                              : item.rs_accel_state === 'DECELERATING'
                              ? '▼ Fading'
                              : '▲ Steady';
                          const accelCol =
                            item.rs_accel_state === 'ACCELERATING'
                              ? '#00E676'
                              : item.rs_accel_state === 'DECELERATING'
                              ? '#f43f5e'
                              : '#38bdf8';
                          return (
                            <div
                              style={{ display: 'flex', flexDirection: 'column', gap: '3px' }}
                              title={`13W Slope: ${item.rs_slope_13w_pct >= 0 ? '+' : ''}${item.rs_slope_13w_pct ?? 0}% · 4W ROC: ${item.rs_roc_4w >= 0 ? '+' : ''}${item.rs_roc_4w ?? 0}% · RS MA Stack: ${item.rs_ma_stack_bullish ? 'Aligned' : 'Mixed'}`}
                            >
                              <div style={{ display: 'flex', alignItems: 'center', gap: '5px' }}>
                                <span
                                  style={{
                                    padding: '1px 6px',
                                    borderRadius: '5px',
                                    fontSize: '0.67rem',
                                    fontWeight: 800,
                                    color: rtColor,
                                    background: `${rtColor}1a`,
                                    border: `1px solid ${rtColor}44`,
                                  }}
                                >
                                  {rtLabel}
                                </span>
                                <span style={{ fontSize: '0.72rem', fontWeight: 900, color: rtColor }}>
                                  {rtScore}
                                </span>
                              </div>
                              <div style={{ display: 'flex', alignItems: 'center', gap: '6px', fontSize: '0.64rem', color: '#94a3b8' }}>
                                <span>R² {Number(item.rs_r2_13w ?? 0).toFixed(2)}</span>
                                <span>·</span>
                                <span>{item.rs_weeks_above_10w ?? 0}w&gt;10W</span>
                                <span>·</span>
                                <span style={{ color: accelCol, fontWeight: 700 }}>{accelTxt}</span>
                                {item.rs_ma_stack_bullish && (
                                  <span style={{ color: '#34d399', fontWeight: 800 }}>· Stack✓</span>
                                )}
                              </div>
                            </div>
                          );
                        })()}
                      </td>

                      {/* 10. 52W RS Line Sparkline */}
                      <td
                        style={{ padding: '8px 8px', cursor: 'pointer' }}
                        onMouseEnter={(e) => {
                          const rect = e.currentTarget.getBoundingClientRect();
                          const renderBelow = rect.top < 160;
                          setHoverInfo({
                            item,
                            x: rect.left + rect.width / 2,
                            y: renderBelow ? rect.bottom + 8 : rect.top - 8,
                            renderBelow,
                          });
                        }}
                        onMouseLeave={() => setHoverInfo(null)}
                      >
                        <RsSparkline
                          data={item.sparkline}
                          ma10Data={item.rs_ma10_sparkline}
                          dtlLine={item.rs_dtl_line}
                          status={item.pattern_status}
                          isBlueDot={item.is_blue_dot}
                          rsVsHigh={item.rs_vs_high}
                        />
                      </td>

                      {/* 11. Daily Trading Volume (50D Avg Shares, Today's Volume & Daily RVOL) */}
                      <td style={{ padding: '10px 8px', fontFamily: 'monospace', whiteSpace: 'nowrap' }}>
                        {(() => {
                          const avg50d = item.avg_daily_vol_50d ?? Math.round((item.volume_20w_avg || 0) / 5);
                          const todayVol = item.daily_volume ?? Math.round((item.current_volume || 0) / 5);
                          const dRvol = Number(item.daily_rvol ?? item.vol_ratio ?? 1);
                          return (
                            <div style={{ display: 'flex', flexDirection: 'column', gap: '2px', fontSize: '0.71rem' }}>
                              <span style={{ color: avg50d >= 500000 ? '#10b981' : '#e2e8f0', fontWeight: 800 }}>
                                50D: {formatShares(avg50d)}
                              </span>
                              <span
                                style={{
                                  fontSize: '0.66rem',
                                  color:
                                    dRvol >= 1.4
                                      ? '#00f2fe'
                                      : dRvol <= 0.65
                                      ? '#fbbf24'
                                      : '#94a3b8',
                                  fontWeight: dRvol >= 1.4 ? 800 : 600,
                                }}
                              >
                                Day: {formatShares(todayVol)} ({dRvol.toFixed(2)}x{dRvol >= 1.4 ? ' 🔥' : dRvol <= 0.65 ? ' 💧' : ''})
                              </span>
                            </div>
                          );
                        })()}
                      </td>

                      {/* 11b. Daily Dollar Volume ($M/day) & Market Cap */}
                      <td style={{ padding: '10px 8px', fontFamily: 'monospace', whiteSpace: 'nowrap' }}>
                        <div style={{ display: 'flex', flexDirection: 'column', gap: '2px', fontSize: '0.72rem' }}>
                          <span style={{ color: (item.dollar_vol_m || 0) >= 20 ? '#38bdf8' : '#cbd5e1', fontWeight: 700 }}>
                            ${Number(item.dollar_vol_m || 0).toFixed(1)}M/d
                          </span>
                          <span style={{ fontSize: '0.66rem', color: '#94a3b8' }}>
                            {item.market_cap > 0 ? formatMcap(item.market_cap, 0) : 'Liquid Equity'}
                          </span>
                        </div>
                      </td>

                      {/* 12. ADR% & Ross Haber Personality */}
                      <td style={{ padding: '10px 8px', fontFamily: 'monospace', whiteSpace: 'nowrap' }}>
                        <div style={{ display: 'flex', flexDirection: 'column', gap: '3px' }}>
                          <span
                            style={{
                              color:
                                item.adr_pct <= 3.5
                                  ? '#10b981'
                                  : item.adr_pct <= 6.0
                                  ? '#f59e0b'
                                  : '#f87171',
                              fontWeight: 800,
                              fontSize: '0.76rem',
                            }}
                          >
                            {item.adr_pct ? `${item.adr_pct.toFixed(1)}% ADR` : '—'}
                          </span>
                          <span
                            style={{
                              fontSize: '0.64rem',
                              color:
                                item.adr_pct <= 3.5
                                  ? '#34d399'
                                  : item.adr_pct <= 6.0
                                  ? '#fbbf24'
                                  : '#fca5a5',
                            }}
                          >
                            {item.adr_pct <= 3.5
                              ? 'Tight (Full)'
                              : item.adr_pct <= 6.0
                              ? 'In-Between'
                              : 'Wide & Loose'}
                          </span>
                        </div>
                      </td>

                      {/* 13. Zacks Rank & Earnings Countdown */}
                      <td style={{ padding: '10px 8px', fontFamily: 'monospace', whiteSpace: 'nowrap' }}>
                        <div style={{ display: 'flex', flexDirection: 'column', gap: '2px', fontSize: '0.72rem' }}>
                          <span>
                            {item.zacks_rank === 1 && (
                              <strong style={{ color: '#10b981' }}>#1 Strong Buy</strong>
                            )}
                            {item.zacks_rank === 2 && <strong style={{ color: '#34d399' }}>#2 Buy</strong>}
                            {item.zacks_rank === 3 && <span style={{ color: '#f59e0b' }}>#3 Hold</span>}
                            {item.zacks_rank >= 4 && (
                              <span style={{ color: '#64748b' }}>#{item.zacks_rank}</span>
                            )}
                          </span>
                          <span
                            style={{
                              fontSize: '0.66rem',
                              color: earnColor,
                              display: 'inline-flex',
                              alignItems: 'center',
                              gap: '3px',
                            }}
                          >
                            {(earnColor === '#ef4444' || earnColor === '#f59e0b') && (
                              <AlertCircle size={11} />
                            )}
                            Earn: {earnText}
                          </span>
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>

            {filteredAndSortedData.length === 0 && (
              <div style={{ padding: '3rem', textAlign: 'center', color: '#94a3b8', fontFamily: 'monospace' }}>
                <p style={{ margin: '0 0 8px 0', fontSize: '0.95rem', color: '#e2e8f0' }}>
                  No stocks matched the current filter combination.
                </p>
                <button
                  type="button"
                  onClick={resetAllFilters}
                  style={{
                    padding: '6px 14px',
                    borderRadius: '6px',
                    border: '1px solid #38bdf8',
                    background: 'rgba(56, 189, 248, 0.15)',
                    color: '#38bdf8',
                    fontFamily: 'monospace',
                    fontWeight: 700,
                    cursor: 'pointer',
                  }}
                >
                  Reset All Filters
                </button>
              </div>
            )}
          </div>
        </div>

        {/* RIGHT: Split-Screen Live RS Line & MarketSurge Chart Dock */}
        {splitView && (
          <div
            style={{
              background: '#070b12',
              border: '1px solid rgba(56, 189, 248, 0.35)',
              borderRadius: '12px',
              overflow: 'hidden',
              position: 'sticky',
              top: '12px',
              display: 'flex',
              flexDirection: 'column',
            }}
          >
            <div
              style={{
                padding: '0.65rem 1rem',
                background: 'linear-gradient(90deg, rgba(15, 23, 42, 0.98), rgba(9, 13, 22, 0.98))',
                borderBottom: '1px solid rgba(56, 189, 248, 0.25)',
                display: 'flex',
                justifyContent: 'space-between',
                alignItems: 'center',
              }}
            >
              <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                <span
                  style={{
                    padding: '3px 9px',
                    borderRadius: '6px',
                    background: 'rgba(0, 230, 118, 0.16)',
                    border: '1px solid #00E676',
                    color: '#00E676',
                    fontFamily: 'monospace',
                    fontWeight: 900,
                    fontSize: '0.9rem',
                  }}
                >
                  {selectedTicker}
                </span>
                <span style={{ fontSize: '0.76rem', color: '#cbd5e1', fontFamily: 'monospace' }}>
                  Live RS Line + MarketSurge Pattern Inspector
                </span>
              </div>
              <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
                <button
                  type="button"
                  onClick={() => {
                    setModalFullscreen(true);
                    setActiveModalTicker(selectedTicker);
                  }}
                  style={{
                    padding: '4px 9px',
                    borderRadius: '5px',
                    border: '1px solid rgba(56, 189, 248, 0.45)',
                    background: 'rgba(56, 189, 248, 0.18)',
                    color: '#38bdf8',
                    fontSize: '0.72rem',
                    fontFamily: 'monospace',
                    fontWeight: 800,
                    cursor: 'pointer',
                    display: 'flex',
                    alignItems: 'center',
                    gap: '4px',
                  }}
                >
                  <Maximize2 size={12} /> Full Chart
                </button>
                <button
                  type="button"
                  onClick={() => setSplitView(false)}
                  style={{
                    padding: '4px 7px',
                    borderRadius: '5px',
                    border: '1px solid rgba(148,163,184,0.25)',
                    background: 'transparent',
                    color: '#94a3b8',
                    cursor: 'pointer',
                  }}
                >
                  <X size={14} />
                </button>
              </div>
            </div>
            <div style={{ padding: '0.4rem' }}>
              <UnifiedPlotlyChart
                ticker={selectedTicker}
                onSelectTicker={(sym) => setSelectedTicker(sym)}
              />
            </div>
          </div>
        )}
      </div>

      {/* ===================================================================== */}
      {/* 5. SPARKLINE HOVER TELEMETRY POPOVER                                  */}
      {/* ===================================================================== */}
      {hoverInfo && (
        <div
          style={{
            position: 'fixed',
            top: hoverInfo.y,
            left: hoverInfo.x,
            transform: `translateX(-50%) ${hoverInfo.renderBelow ? '' : 'translateY(-100%)'}`,
            background: 'rgba(9, 13, 22, 0.98)',
            border: '1px solid rgba(56, 189, 248, 0.5)',
            padding: '10px 12px',
            borderRadius: '8px',
            zIndex: 999999,
            width: '215px',
            boxShadow: '0 10px 24px rgba(0,0,0,0.75)',
            pointerEvents: 'none',
            fontFamily: 'monospace',
            fontSize: '0.74rem',
          }}
        >
          <div
            style={{
              color: '#38bdf8',
              fontWeight: 900,
              marginBottom: '6px',
              borderBottom: '1px solid rgba(148,163,184,0.16)',
              paddingBottom: '4px',
              textAlign: 'center',
            }}
          >
            {hoverInfo.item.ticker} · 52W RS Line
          </div>
          <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: '3px' }}>
            <span style={{ color: '#94a3b8' }}>52W RS Peak:</span>
            <strong style={{ color: '#10b981' }}>
              {Math.max(...hoverInfo.item.sparkline).toFixed(3)}
            </strong>
          </div>
          <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: '3px' }}>
            <span style={{ color: '#94a3b8' }}>Current RS:</span>
            <strong style={{ color: '#00E676' }}>
              {hoverInfo.item.sparkline[hoverInfo.item.sparkline.length - 1].toFixed(3)} ({hoverInfo.item.rs_vs_high}%)
            </strong>
          </div>
          <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: '3px' }}>
            <span style={{ color: '#94a3b8' }}>52W RS Low:</span>
            <strong style={{ color: '#ef4444' }}>
              {Math.min(...hoverInfo.item.sparkline).toFixed(3)}
            </strong>
          </div>
          {hoverInfo.item.rs_trend_label && (
            <div
              style={{
                borderTop: '1px solid rgba(148,163,184,0.16)',
                paddingTop: '4px',
                marginTop: '4px',
                display: 'flex',
                flexDirection: 'column',
                gap: '2px',
              }}
            >
              <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                <span style={{ color: '#94a3b8' }}>RS Line Trend:</span>
                <strong style={{ color: hoverInfo.item.rs_trend_color || '#38bdf8' }}>
                  {hoverInfo.item.rs_trend_label} ({hoverInfo.item.rs_trend_score}/99)
                </strong>
              </div>
              <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.68rem', color: '#cbd5e1' }}>
                <span>4W/13W ROC: {hoverInfo.item.rs_roc_4w >= 0 ? '+' : ''}{hoverInfo.item.rs_roc_4w ?? 0}% / {hoverInfo.item.rs_roc_13w >= 0 ? '+' : ''}{hoverInfo.item.rs_roc_13w ?? 0}%</span>
                <span>R² {Number(hoverInfo.item.rs_r2_13w ?? 0).toFixed(2)} · {hoverInfo.item.rs_weeks_above_10w ?? 0}w&gt;10W</span>
              </div>
              <div style={{ fontSize: '0.64rem', color: '#f59e0b' }}>
                --- Amber Dashed = RS-10W MA {hoverInfo.item.rs_dtl_breakout ? '• Gold = DTL Break' : ''}
              </div>
            </div>
          )}
          {hoverInfo.item.buy_point > 0 && (
            <div
              style={{
                display: 'flex',
                justifyContent: 'space-between',
                borderTop: '1px solid rgba(148,163,184,0.16)',
                paddingTop: '4px',
                marginTop: '4px',
              }}
            >
              <span style={{ color: '#94a3b8' }}>MS Buy Pt:</span>
              <strong style={{ color: '#c084fc' }}>${Number(hoverInfo.item.buy_point).toFixed(2)}</strong>
            </div>
          )}
        </div>
      )}

      {/* ===================================================================== */}
      {/* 6. INTERACTIVE RS LINE + MARKET-SURGE CHART MODAL                      */}
      {/* ===================================================================== */}
      {activeModalTicker && (
        <div
          style={{
            position: 'fixed',
            inset: 0,
            backgroundColor: 'rgba(7, 11, 18, 0.88)',
            backdropFilter: 'blur(8px)',
            zIndex: 99999,
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            padding: modalFullscreen ? 0 : '1.25rem',
          }}
          onClick={() => setActiveModalTicker(null)}
        >
          <div
            style={{
              background: '#090d16',
              border: modalFullscreen ? 'none' : '1px solid rgba(56, 189, 248, 0.35)',
              borderRadius: modalFullscreen ? 0 : '14px',
              width: modalFullscreen ? '100vw' : '96vw',
              maxWidth: modalFullscreen ? '100vw' : '1440px',
              height: modalFullscreen ? '100vh' : '90vh',
              display: 'flex',
              flexDirection: 'column',
              boxShadow: '0 25px 50px -12px rgba(0, 0, 0, 0.8)',
              overflow: 'hidden',
            }}
            onClick={(e) => e.stopPropagation()}
          >
            <div
              style={{
                padding: '0.75rem 1.25rem',
                borderBottom: '1px solid rgba(148, 163, 184, 0.16)',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'space-between',
                background: '#0f172a',
              }}
            >
              <div style={{ display: 'flex', alignItems: 'center', gap: '12px', flexWrap: 'wrap' }}>
                <div
                  style={{
                    background: 'rgba(0, 230, 118, 0.15)',
                    color: '#00E676',
                    border: '1px solid #00E676',
                    borderRadius: '8px',
                    padding: '4px 12px',
                    fontWeight: 900,
                    fontSize: '1.05rem',
                    fontFamily: 'monospace',
                    display: 'flex',
                    alignItems: 'center',
                    gap: '6px',
                  }}
                >
                  <BarChart2 size={17} />
                  <span>{activeModalTicker}</span>
                </div>
                <span style={{ color: '#cbd5e1', fontSize: '0.84rem', fontFamily: 'monospace' }}>
                  Institutional 4-Pane Chart · <strong>IBD Relative Strength (RS) Line</strong> +{' '}
                  <strong style={{ color: '#c084fc' }}>MarketSurge Official Buy Point</strong>
                </span>
              </div>

              <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                <button
                  type="button"
                  onClick={() => setModalFullscreen((f) => !f)}
                  style={{
                    background: 'rgba(56, 189, 248, 0.15)',
                    border: '1px solid rgba(56, 189, 248, 0.45)',
                    color: '#38bdf8',
                    borderRadius: '7px',
                    padding: '5px 11px',
                    cursor: 'pointer',
                    display: 'flex',
                    alignItems: 'center',
                    gap: '5px',
                    fontSize: '0.78rem',
                    fontFamily: 'monospace',
                    fontWeight: 800,
                  }}
                >
                  <Maximize2 size={14} />
                  {modalFullscreen ? 'Windowed Modal' : 'Expand Full Screen'}
                </button>
                <button
                  type="button"
                  onClick={() => setActiveModalTicker(null)}
                  style={{
                    background: 'rgba(239, 68, 68, 0.16)',
                    border: '1px solid rgba(239, 68, 68, 0.45)',
                    color: '#f87171',
                    borderRadius: '7px',
                    padding: '5px 11px',
                    cursor: 'pointer',
                    display: 'flex',
                    alignItems: 'center',
                    gap: '5px',
                    fontSize: '0.78rem',
                    fontFamily: 'monospace',
                    fontWeight: 800,
                  }}
                >
                  <X size={15} /> Close
                </button>
              </div>
            </div>

            <div style={{ flex: 1, padding: '0.5rem', overflow: 'y-auto', background: '#070b12' }}>
              <UnifiedPlotlyChart
                ticker={activeModalTicker}
                onSelectTicker={(sym) => setActiveModalTicker(sym)}
                externalFullscreen={modalFullscreen}
                onToggleFullscreen={(val) => setModalFullscreen(val)}
              />
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
