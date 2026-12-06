import React, { useState } from 'react';
import { ShieldCheck, AlertTriangle, Activity, ChevronDown, ChevronUp } from 'lucide-react';

export const StockPersonalityBadge = ({ personality, compact = false }) => {
  if (!personality || !personality.tier_label) return null;

  const isTight = personality.personality_tier === 'TIGHT_AND_ORDERLY' || (personality.adr_metrics?.adr_10d <= 3.5);
  const isLoose = personality.personality_tier === 'WIDE_AND_LOOSE' || (personality.adr_metrics?.adr_10d > 6.0);

  const tierColor = isTight ? '#10b981' : isLoose ? '#ef4444' : '#f59e0b';
  const bgColor = isTight ? 'rgba(16, 185, 129, 0.15)' : isLoose ? 'rgba(239, 68, 68, 0.15)' : 'rgba(245, 158, 11, 0.15)';
  const borderColor = isTight ? '#10b981' : isLoose ? '#ef4444' : '#f59e0b';

  const adrText = personality.adr_metrics ? `${personality.adr_metrics.adr_10d}%` : '';
  const expRatio = personality.adr_expansion_ratio ?? personality.adr_metrics?.expansion_ratio;
  const distGuard = personality.dist_to_guardian_pct;

  if (compact) {
    return (
      <span
        style={{
          display: 'inline-flex',
          alignItems: 'center',
          gap: '4px',
          background: bgColor,
          color: tierColor,
          border: `1px solid ${borderColor}`,
          padding: '2px 8px',
          borderRadius: '12px',
          fontSize: '0.76rem',
          fontWeight: '700',
          fontFamily: 'monospace',
        }}
        title={`Ross Haber Stock Personality: ${personality.tier_label} (${personality.sizing_recommendation})`}
      >
        {isTight && <ShieldCheck size={12} />}
        {isLoose && <AlertTriangle size={12} />}
        {!isTight && !isLoose && <Activity size={12} />}
        {personality.tier_label} {adrText && `(${adrText})`}
      </span>
    );
  }

  return (
    <div
      style={{
        background: 'rgba(15, 23, 42, 0.75)',
        border: `1px solid ${borderColor}66`,
        borderLeft: `3px solid ${borderColor}`,
        borderRadius: '8px',
        padding: '0.65rem 0.8rem',
        marginTop: '0.65rem',
        fontFamily: 'monospace',
      }}
    >
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '0.35rem', gap: '6px', flexWrap: 'wrap' }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
          {isTight && <ShieldCheck size={15} color="#10b981" />}
          {isLoose && <AlertTriangle size={15} color="#ef4444" />}
          {!isTight && !isLoose && <Activity size={15} color="#f59e0b" />}
          <strong style={{ color: tierColor, fontSize: '0.84rem', fontFamily: 'sans-serif' }}>
            {personality.tier_label}
          </strong>
        </div>
        <span style={{ fontSize: '0.71rem', color: '#cbd5e1', background: 'rgba(2, 6, 23, 0.65)', padding: '2px 6px', borderRadius: '4px' }}>
          10D: <strong>{personality.adr_metrics?.adr_10d}%</strong> · 20D: <strong>{personality.adr_metrics?.adr_20d}%</strong>
          {expRatio != null && (
            <span style={{ color: expRatio >= 1.4 ? '#fb7185' : expRatio >= 1.15 ? '#fbbf24' : '#34d399', marginLeft: '5px' }}>
              ({expRatio}x)
            </span>
          )}
        </span>
      </div>

      <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.73rem', color: '#cbd5e1', gap: '8px', flexWrap: 'wrap' }}>
        <span>
          Size: <strong style={{ color: tierColor }}>{personality.max_allocation_pct || 60}% Book</strong>
        </span>
        {personality.guardian_ma && (
          <span>
            Guard: <strong style={{ color: '#60a5fa' }}>{personality.guardian_ma}</strong> ({personality.guardian_respect_score}%
            {distGuard != null ? ` · ${distGuard >= 0 ? '+' : ''}${distGuard}%` : ''})
          </span>
        )}
      </div>

      {personality.character_change && personality.character_change.character_change_detected && (
        <div
          style={{
            marginTop: '0.42rem',
            padding: '0.35rem 0.55rem',
            background: 'rgba(239, 68, 68, 0.16)',
            borderLeft: '3px solid #ef4444',
            borderRadius: '4px',
            color: '#fca5a5',
            fontSize: '0.72rem',
            fontFamily: 'sans-serif',
            lineHeight: '1.35',
          }}
        >
          {personality.character_change.signal}
        </div>
      )}
    </div>
  );
};

export const RossHaberPersonalityPanel = ({ personality }) => {
  const [showPlaybook, setShowPlaybook] = useState(false);

  if (!personality || !personality.tier_label) return null;

  const isTight = personality.personality_tier === 'TIGHT_AND_ORDERLY';
  const isLoose = personality.personality_tier === 'WIDE_AND_LOOSE';
  const tierColor = isTight ? '#10b981' : isLoose ? '#ef4444' : '#f59e0b';

  const adr10 = Number(personality.adr_metrics?.adr_10d ?? 0);
  const adr20 = Number(personality.adr_metrics?.adr_20d ?? 0);
  const adr50 = Number(personality.adr_metrics?.adr_50d ?? 0);
  const effAdr = Number(personality.effective_adr ?? personality.adr_metrics?.effective_adr ?? ((adr10 * 0.6) + (adr20 * 0.4)));
  const expRatio = Number(personality.adr_expansion_ratio ?? personality.adr_metrics?.expansion_ratio ?? (adr50 > 0 ? adr10 / adr50 : 1.0));
  const expColor = expRatio >= 1.4 ? '#fb7185' : expRatio >= 1.15 ? '#fbbf24' : '#34d399';

  const markerLeftPct = Math.max(2, Math.min(98, (effAdr / 10.0) * 100));
  const maxAlloc = Number(personality.max_allocation_pct || (isTight ? 100 : isLoose ? 30 : 60));

  const cc = personality.character_change || {};
  const ccAlert = Boolean(cc.character_change_detected);
  const ccStatus = String(cc.status || 'NORMAL_GLIDE').replace(/_/g, ' ');
  const ccStatusColor = ccAlert ? '#fb7185' : cc.warning_level === 'MEDIUM' ? '#fbbf24' : '#34d399';
  const ord = personality.orderliness_metrics || {};
  const tightCloses = ord.tight_closes_10d ?? cc.tight_closes_10d;
  const wideBars = ord.wide_bars_10d ?? cc.wide_bars_10d;
  const ordLabel = ord.orderliness_label || cc.orderliness_label;

  const guardPrice = personality.guardian_ma_price ?? personality.ma_prices?.[personality.guardian_ma];
  const guardDist = personality.dist_to_guardian_pct ?? personality.ma_dist_pct?.[personality.guardian_ma];

  return (
    <div
      data-testid="ross-haber-panel"
      style={{
        background: 'rgba(15, 23, 42, 0.72)',
        border: `1px solid ${tierColor}44`,
        borderLeft: `3px solid ${tierColor}`,
        borderRadius: '8px',
        padding: '0.6rem',
        display: 'flex',
        flexDirection: 'column',
        gap: '0.45rem',
      }}
    >
      {/* Header: Ross Haber Title + Tier + Max Size */}
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '6px', flexWrap: 'wrap' }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: '5px' }}>
          <ShieldCheck size={14} color={tierColor} />
          <span style={{ fontSize: '0.71rem', fontWeight: 800, color: tierColor, letterSpacing: '0.03em' }}>
            ROSS HABER PERSONALITY
          </span>
        </div>
        <div style={{ display: 'flex', alignItems: 'center', gap: '4px', fontFamily: 'monospace' }}>
          <span
            style={{
              background: personality.badge_color || `${tierColor}22`,
              color: tierColor,
              border: `1px solid ${tierColor}66`,
              padding: '1px 6px',
              borderRadius: '4px',
              fontSize: '0.6rem',
              fontWeight: 800,
            }}
          >
            {personality.tier_label}
          </span>
          <span
            style={{
              background: 'rgba(2, 6, 23, 0.65)',
              color: '#cbd5e1',
              border: '1px solid rgba(148, 163, 184, 0.25)',
              padding: '1px 5px',
              borderRadius: '4px',
              fontSize: '0.59rem',
              fontWeight: 700,
            }}
          >
            Max {maxAlloc}%
          </span>
        </div>
      </div>

      {/* ADR Pulse Strip + Visual 3-Tier Scale */}
      <div data-testid="rh-adr-meter" style={{ display: 'flex', flexDirection: 'column', gap: '0.32rem' }}>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(4, 1fr)', gap: '4px', fontFamily: 'monospace' }}>
          <div style={{ background: 'rgba(2, 6, 23, 0.58)', padding: '4px', borderRadius: '5px', textAlign: 'center' }}>
            <div style={{ fontSize: '0.54rem', color: '#94a3b8' }}>10D ADR</div>
            <div style={{ fontSize: '0.75rem', fontWeight: 800, color: tierColor }}>{adr10.toFixed(2)}%</div>
          </div>
          <div style={{ background: 'rgba(2, 6, 23, 0.58)', padding: '4px', borderRadius: '5px', textAlign: 'center' }}>
            <div style={{ fontSize: '0.54rem', color: '#94a3b8' }}>20D ADR</div>
            <div style={{ fontSize: '0.75rem', fontWeight: 800, color: '#e2e8f0' }}>{adr20.toFixed(2)}%</div>
          </div>
          <div style={{ background: 'rgba(2, 6, 23, 0.58)', padding: '4px', borderRadius: '5px', textAlign: 'center' }}>
            <div style={{ fontSize: '0.54rem', color: '#94a3b8' }}>50D ADR</div>
            <div style={{ fontSize: '0.75rem', fontWeight: 800, color: '#94a3b8' }}>{adr50.toFixed(2)}%</div>
          </div>
          <div style={{ background: 'rgba(2, 6, 23, 0.58)', padding: '4px', borderRadius: '5px', textAlign: 'center' }}>
            <div style={{ fontSize: '0.54rem', color: '#94a3b8' }}>10D/50D</div>
            <div style={{ fontSize: '0.75rem', fontWeight: 800, color: expColor }}>{expRatio.toFixed(2)}x</div>
          </div>
        </div>

        {/* 0–3.5% Tight | 3.5–6% Mid | 6–10%+ Wide bar with pin */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: '2px' }}>
          <div style={{ position: 'relative', height: '7px', borderRadius: '999px', overflow: 'visible', display: 'flex', background: 'rgba(2, 6, 23, 0.7)' }}>
            <div style={{ width: '35%', height: '100%', background: 'rgba(16, 185, 129, 0.5)', borderTopLeftRadius: '999px', borderBottomLeftRadius: '999px' }} />
            <div style={{ width: '25%', height: '100%', background: 'rgba(245, 158, 11, 0.5)' }} />
            <div style={{ width: '40%', height: '100%', background: 'rgba(239, 68, 68, 0.5)', borderTopRightRadius: '999px', borderBottomRightRadius: '999px' }} />
            <div
              title={`Effective ADR: ${effAdr.toFixed(2)}%`}
              style={{
                position: 'absolute',
                left: `calc(${markerLeftPct}% - 4px)`,
                top: '-2px',
                width: '8px',
                height: '11px',
                borderRadius: '2px',
                background: '#f8fafc',
                border: `1.5px solid ${tierColor}`,
                boxShadow: '0 0 6px rgba(0,0,0,0.7)',
              }}
            />
          </div>
          <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.54rem', fontFamily: 'monospace', color: '#64748b' }}>
            <span>0% Tight (≤3.5%)</span>
            <span>Mid (≤6%)</span>
            <span>Eff: <strong style={{ color: tierColor }}>{effAdr.toFixed(2)}%</strong></span>
          </div>
        </div>
      </div>

      {/* Allocation Bar + 10D Orderliness Tape Pills */}
      <div style={{ background: 'rgba(2, 6, 23, 0.55)', padding: '5px 7px', borderRadius: '6px', display: 'flex', flexDirection: 'column', gap: '4px' }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '6px', fontSize: '0.62rem' }}>
          <span style={{ color: '#94a3b8' }}>Sizing Rule:</span>
          <strong style={{ color: tierColor, fontFamily: 'monospace' }}>{personality.sizing_recommendation}</strong>
        </div>
        <div style={{ height: '4px', borderRadius: '999px', background: 'rgba(148, 163, 184, 0.16)', overflow: 'hidden' }}>
          <div style={{ width: `${Math.min(100, maxAlloc)}%`, height: '100%', background: tierColor, borderRadius: '999px' }} />
        </div>
        {tightCloses != null && (
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', fontSize: '0.58rem', fontFamily: 'monospace', color: '#cbd5e1', paddingTop: '1px' }}>
            <span>Tight Closes: <strong>{tightCloses}/10</strong> · Wide Bars: <strong>{wideBars}/10</strong></span>
            <span style={{ color: ordLabel === 'TIGHT / ORDERLY' ? '#34d399' : ordLabel === 'CHOPPY / WIDE' ? '#fb7185' : '#94a3b8', fontWeight: 800 }}>
              {ordLabel}
            </span>
          </div>
        )}
      </div>

      {/* Guardian MA 4-Tile Matrix */}
      <div data-testid="rh-guardian-matrix" style={{ background: 'rgba(2, 6, 23, 0.55)', padding: '5px 7px', borderRadius: '6px' }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '4px', gap: '4px', flexWrap: 'wrap' }}>
          <span style={{ fontSize: '0.62rem', color: '#94a3b8' }}>Guardian Institutional MA</span>
          <span style={{ fontSize: '0.63rem', fontFamily: 'monospace', fontWeight: 800, color: '#60a5fa' }}>
            🛡️ {personality.guardian_ma} ({personality.guardian_respect_score}%)
            {guardPrice > 0 ? ` · $${Number(guardPrice).toFixed(2)}` : ''}
            {guardDist != null ? ` (${guardDist >= 0 ? '+' : ''}${guardDist}%)` : ''}
          </span>
        </div>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(4, 1fr)', gap: '4px', fontFamily: 'monospace' }}>
          {personality.ma_matrix && Object.entries(personality.ma_matrix).map(([ma, score]) => {
            const isBest = ma === personality.guardian_ma;
            const testsN = personality.ma_tests?.[ma];
            const dist = personality.ma_dist_pct?.[ma];
            const px = personality.ma_prices?.[ma];
            return (
              <div
                key={ma}
                title={px > 0 ? `${ma}: $${Number(px).toFixed(2)}` : ma}
                style={{
                  background: isBest ? 'rgba(59, 130, 246, 0.16)' : 'rgba(15, 23, 42, 0.72)',
                  padding: '4px 3px',
                  borderRadius: '5px',
                  textAlign: 'center',
                  border: isBest ? '1px solid rgba(96, 165, 250, 0.65)' : '1px solid rgba(148, 163, 184, 0.12)',
                }}
              >
                <div style={{ fontSize: '0.56rem', color: isBest ? '#93c5fd' : '#94a3b8', fontWeight: 700 }}>{ma}</div>
                <div style={{ fontSize: '0.72rem', fontWeight: 800, color: isBest ? '#ffffff' : '#cbd5e1' }}>{score}%</div>
                <div style={{ height: '3px', margin: '2px 2px', borderRadius: '999px', background: 'rgba(148, 163, 184, 0.16)', overflow: 'hidden' }}>
                  <div style={{ width: `${Math.min(100, Math.max(0, Number(score || 0)))}%`, height: '100%', background: isBest ? '#60a5fa' : '#64748b' }} />
                </div>
                <div style={{ fontSize: '0.53rem', color: dist != null ? (dist >= 0 ? '#34d399' : '#fb7185') : '#64748b' }}>
                  {dist != null ? `${dist >= 0 ? '+' : ''}${dist}%` : ''}{testsN != null ? ` · ${testsN}t` : ''}
                </div>
              </div>
            );
          })}
        </div>
      </div>

      {/* 21-SMA 2-Day Rule & Character Change Monitor */}
      <div
        data-testid="rh-character-monitor"
        style={{
          padding: '5px 7px',
          borderRadius: '6px',
          background: ccAlert ? 'rgba(239, 68, 68, 0.14)' : 'rgba(16, 185, 129, 0.08)',
          border: ccAlert ? '1px solid rgba(239, 68, 68, 0.5)' : '1px solid rgba(16, 185, 129, 0.25)',
        }}
      >
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '2px', gap: '6px' }}>
          <span style={{ fontSize: '0.64rem', fontWeight: 800, color: ccStatusColor }}>
            {ccAlert ? '🚨 Character Change Monitor' : '✅ 21-SMA Trend Integrity'}
          </span>
          <span
            style={{
              fontSize: '0.57rem',
              fontFamily: 'monospace',
              fontWeight: 800,
              color: ccStatusColor,
              background: 'rgba(2, 6, 23, 0.55)',
              padding: '1px 5px',
              borderRadius: '4px',
            }}
          >
            {ccStatus}
            {cc.consecutive_closes_below_21 > 0
              ? ` · -${cc.consecutive_closes_below_21}d`
              : cc.consecutive_closes_above_21 > 0
                ? ` · +${cc.consecutive_closes_above_21}d`
                : ''}
          </span>
        </div>
        <div style={{ fontSize: '0.65rem', color: '#e2e8f0', lineHeight: 1.35 }}>
          {cc.signal || 'Stock behaving orderly above key support averages.'}
        </div>
      </div>

      {/* Collapsible Playbook Rule Detail */}
      {personality.playbook && (
        <div>
          <button
            type="button"
            data-testid="rh-playbook-toggle"
            onClick={() => setShowPlaybook((s) => !s)}
            style={{
              width: '100%',
              display: 'flex',
              justifyContent: 'space-between',
              alignItems: 'center',
              background: 'rgba(2, 6, 23, 0.5)',
              border: '1px solid rgba(148, 163, 184, 0.16)',
              borderRadius: '5px',
              padding: '4px 7px',
              color: '#94a3b8',
              fontSize: '0.61rem',
              fontWeight: 700,
              cursor: 'pointer',
            }}
          >
            <span>📋 Playbook Rule ({personality.tier_label})</span>
            {showPlaybook ? <ChevronUp size={12} /> : <ChevronDown size={12} />}
          </button>
          {showPlaybook && (
            <div
              data-testid="rh-playbook-body"
              style={{
                marginTop: '3px',
                padding: '5px 7px',
                borderRadius: '5px',
                background: 'rgba(2, 6, 23, 0.65)',
                fontSize: '0.64rem',
                color: '#cbd5e1',
                lineHeight: 1.38,
              }}
            >
              {personality.playbook}
            </div>
          )}
        </div>
      )}
    </div>
  );
};

export default StockPersonalityBadge;
