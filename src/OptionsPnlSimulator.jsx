import React, { useState, useEffect, useMemo } from 'react';
import { Sliders, Shield, TrendingUp, Activity, Layers } from 'lucide-react';

// Pure JS Black-Scholes helpers (zero network latency)
function normCdf(x) {
  const t = 1 / (1 + 0.2316419 * Math.abs(x));
  const d = 0.3989423 * Math.exp((-x * x) / 2);
  const p = d * t * (0.3193815 + t * (-0.3565638 + t * (1.781478 + t * (-1.821256 + t * 1.330274))));
  return x > 0 ? 1 - p : p;
}

function normPdf(x) {
  return 0.39894228 * Math.exp(-0.5 * x * x);
}

function bsOption(S, K, T, r, sigma, isCall) {
  const safeS = Math.max(0.01, S);
  const safeK = Math.max(0.01, K);
  if (T <= 1e-4) {
    const val = isCall ? Math.max(0, safeS - safeK) : Math.max(0, safeK - safeS);
    const delta = isCall ? (safeS > safeK ? 1 : 0) : (safeS < safeK ? -1 : 0);
    return { price: val, delta, gamma: 0, theta: 0, vega: 0 };
  }
  const vol = Math.max(0.04, sigma);
  const sqrtT = Math.sqrt(T);
  const d1 = (Math.log(safeS / safeK) + (r + 0.5 * vol * vol) * T) / (vol * sqrtT);
  const d2 = d1 - vol * sqrtT;
  const pdf = normPdf(d1);
  const disc = Math.exp(-r * T);

  const price = isCall
    ? safeS * normCdf(d1) - safeK * disc * normCdf(d2)
    : safeK * disc * normCdf(-d2) - safeS * normCdf(-d1);
  const delta = isCall ? normCdf(d1) : normCdf(d1) - 1;
  const gamma = pdf / (safeS * vol * sqrtT);
  const theta =
    (-(safeS * pdf * vol) / (2 * sqrtT) - (isCall ? r * safeK * disc * normCdf(d2) : -r * safeK * disc * normCdf(-d2))) /
    365.0;
  const vega = (safeS * pdf * sqrtT) / 100.0;

  return { price, delta, gamma, theta, vega };
}

function snapStrike(spot, mult, step) {
  return Number((Math.round((spot * mult) / step) * step).toFixed(2));
}

export default function OptionsPnlSimulator({ deepAnalytics }) {
  const defaults = deepAnalytics?.scenario_defaults || {};
  const bestSpread = deepAnalytics?.best_spread || null;
  const spot = Number(defaults.spot_price || deepAnalytics?.spot_price || 100);
  const atmIvPct = Number(defaults.atm_iv_pct || deepAnalytics?.greeks_matrix?.vega_volatility?.atm_iv_pct || 35);
  const callWall = defaults.call_wall ?? deepAnalytics?.dealer_positioning?.call_wall ?? null;
  const putWall = defaults.put_wall ?? deepAnalytics?.dealer_positioning?.put_wall ?? null;
  const zeroGamma = defaults.zero_gamma ?? deepAnalytics?.dealer_positioning?.zero_gamma ?? null;
  const step = spot < 40 ? 1 : spot < 150 ? 2.5 : 5;

  const [strategy, setStrategy] = useState(defaults.default_strategy || 'Bull Call Debit');
  const [longStrike, setLongStrike] = useState(defaults.default_long_strike || snapStrike(spot, 1.0, step));
  const [shortStrike, setShortStrike] = useState(defaults.default_short_strike || snapStrike(spot, 1.06, step));
  const [dte, setDte] = useState(Number(defaults.default_dte || 30));
  const [daysForward, setDaysForward] = useState(0);
  const [ivShockPct, setIvShockPct] = useState(0); // percentage pts change, e.g. -10 or +15
  const [contracts, setContracts] = useState(1);

  // Sync defaults when ticker changes
  useEffect(() => {
    const defStrat = defaults.default_strategy || 'Bull Call Debit';
    setStrategy(defStrat);
    applyStrategyDefaults(defStrat);
    setDaysForward(0);
    setIvShockPct(0);
  }, [deepAnalytics?.ticker]);

  const applyStrategyDefaults = (strat) => {
    setStrategy(strat);
    if (bestSpread && bestSpread.strategy === strat) {
      setLongStrike(bestSpread.long_strike);
      setShortStrike(bestSpread.short_strike);
      setDte(bestSpread.dte || 30);
      return;
    }
    if (strat === 'Bull Call Debit') {
      setLongStrike(snapStrike(spot, 1.0, step));
      setShortStrike(callWall && callWall > spot ? Number(callWall) : snapStrike(spot, 1.07, step));
    } else if (strat === 'Bull Put Credit') {
      const sk = putWall && putWall < spot ? Number(putWall) : snapStrike(spot, 0.96, step);
      setShortStrike(sk);
      setLongStrike(Number(Math.max(step, sk - step * 2).toFixed(2)));
    } else if (strat === 'Bear Put Debit') {
      setLongStrike(snapStrike(spot, 1.0, step));
      setShortStrike(putWall && putWall < spot ? Number(putWall) : snapStrike(spot, 0.93, step));
    } else if (strat === 'Iron Condor') {
      setLongStrike(putWall && putWall < spot ? Number(putWall) : snapStrike(spot, 0.93, step));
      setShortStrike(callWall && callWall > spot ? Number(callWall) : snapStrike(spot, 1.07, step));
    } else if (strat === 'Long Call' || strat === 'Long Put' || strat === 'Calendar Spread') {
      setLongStrike(snapStrike(spot, 1.0, step));
      setShortStrike(snapStrike(spot, strat === 'Calendar Spread' ? 1.0 : 1.06, step));
    }
  };

  const baseSigma = Math.max(0.08, atmIvPct / 100.0);
  const r = 0.045;

  // Evaluate portfolio P&L and Greeks at arbitrary (S_eval, t_rem_years, sigma_eval) relative to initial entry cost
  const evalPosition = useMemo(() => {
    const T0 = Math.max(1 / 365, dte / 365.0);
    const wingW = Math.max(step, step * 2);

    const priceCombo = (S_eval, T_rem, sig_eval) => {
      const sig = Math.max(0.05, sig_eval);
      if (strategy === 'Bull Call Debit') {
        const l1 = bsOption(S_eval, longStrike, T_rem, r, sig, true);
        const s1 = bsOption(S_eval, shortStrike, T_rem, r, sig, true);
        return {
          val: l1.price - s1.price,
          delta: l1.delta - s1.delta,
          gamma: l1.gamma - s1.gamma,
          theta: l1.theta - s1.theta,
          vega: l1.vega - s1.vega,
        };
      }
      if (strategy === 'Bull Put Credit') {
        const s1 = bsOption(S_eval, shortStrike, T_rem, r, sig, false);
        const l1 = bsOption(S_eval, longStrike, T_rem, r, sig, false);
        return {
          val: l1.price - s1.price,
          delta: l1.delta - s1.delta,
          gamma: l1.gamma - s1.gamma,
          theta: l1.theta - s1.theta,
          vega: l1.vega - s1.vega,
        };
      }
      if (strategy === 'Bear Put Debit') {
        const l1 = bsOption(S_eval, longStrike, T_rem, r, sig, false);
        const s1 = bsOption(S_eval, shortStrike, T_rem, r, sig, false);
        return {
          val: l1.price - s1.price,
          delta: l1.delta - s1.delta,
          gamma: l1.gamma - s1.gamma,
          theta: l1.theta - s1.theta,
          vega: l1.vega - s1.vega,
        };
      }
      if (strategy === 'Iron Condor') {
        // Short put at longStrike, long put at longStrike - wingW, short call at shortStrike, long call at shortStrike + wingW
        const sp = bsOption(S_eval, longStrike, T_rem, r, sig, false);
        const lp = bsOption(S_eval, Math.max(0.5, longStrike - wingW), T_rem, r, sig, false);
        const sc = bsOption(S_eval, shortStrike, T_rem, r, sig, true);
        const lc = bsOption(S_eval, shortStrike + wingW, T_rem, r, sig, true);
        return {
          val: (lp.price - sp.price) + (lc.price - sc.price),
          delta: (lp.delta - sp.delta) + (lc.delta - sc.delta),
          gamma: (lp.gamma - sp.gamma) + (lc.gamma - sc.gamma),
          theta: (lp.theta - sp.theta) + (lc.theta - sc.theta),
          vega: (lp.vega - sp.vega) + (lc.vega - sc.vega),
        };
      }
      if (strategy === 'Calendar Spread') {
        const T_back = T_rem + 30 / 365.0;
        const lBack = bsOption(S_eval, longStrike, T_back, r, sig, true);
        const sFront = bsOption(S_eval, longStrike, T_rem, r, sig, true);
        return {
          val: lBack.price - sFront.price,
          delta: lBack.delta - sFront.delta,
          gamma: lBack.gamma - sFront.gamma,
          theta: lBack.theta - sFront.theta,
          vega: lBack.vega - sFront.vega,
        };
      }
      const isCall = strategy === 'Long Call';
      return bsOption(S_eval, longStrike, T_rem, r, sig, isCall);
    };

    const entry = priceCombo(spot, T0, baseSigma);
    const entryCostPerShare = entry.val; // positive = debit, negative = credit
    const clampedDays = Math.min(dte, Math.max(0, daysForward));
    const T_cur = Math.max(1e-4, (dte - clampedDays) / 365.0);
    const sig_cur = Math.max(0.05, baseSigma + ivShockPct / 100.0);
    const curState = priceCombo(spot, T_cur, sig_cur);

    // Price grid from -22% to +22% around spot
    const gridPts = [];
    const lowS = spot * 0.78;
    const highS = spot * 1.22;
    const stepsN = 48;
    for (let i = 0; i <= stepsN; i++) {
      const sVal = lowS + (i / stepsN) * (highS - lowS);
      const expRes = priceCombo(sVal, 1e-4, sig_cur);
      const curRes = priceCombo(sVal, T_cur, sig_cur);
      gridPts.push({
        s: sVal,
        pnlExp: (expRes.val - entryCostPerShare) * 100 * contracts,
        pnlCur: (curRes.val - entryCostPerShare) * 100 * contracts,
      });
    }

    const expPnls = gridPts.map((g) => g.pnlExp);
    const maxProfit = Math.max(...expPnls);
    const maxLoss = Math.min(...expPnls);

    // Numerical breakeven(s) where expPnl crosses 0
    const breakevens = [];
    for (let i = 1; i < gridPts.length; i++) {
      const y0 = gridPts[i - 1].pnlExp;
      const y1 = gridPts[i].pnlExp;
      if ((y0 <= 0 && y1 > 0) || (y0 >= 0 && y1 < 0)) {
        const frac = Math.abs(y0) / Math.max(1e-6, Math.abs(y1 - y0));
        breakevens.push(Number((gridPts[i - 1].s + frac * (gridPts[i].s - gridPts[i - 1].s)).toFixed(2)));
      }
    }

    // POP via log-normal sampling over the payoff grid
    let popSum = 0;
    let weightSum = 0;
    for (const pt of gridPts) {
      const z = (Math.log(pt.s / spot) - (r - 0.5 * baseSigma * baseSigma) * T0) / (baseSigma * Math.sqrt(T0));
      const w = normPdf(z);
      weightSum += w;
      if (pt.pnlExp > 0) popSum += w;
    }
    const popPct = weightSum > 0 ? Math.round((popSum / weightSum) * 1000) / 10 : 50.0;

    // 7 x 5 Spot x IV Heatmap
    const spotShifts = [-0.15, -0.10, -0.05, 0, 0.05, 0.10, 0.15];
    const ivShifts = [-30, -15, 0, 15, 30]; // relative % change of current IV or pt shift; using pt shift bounded
    const T_mid = Math.max(1 / 365, (dte * 0.5 - clampedDays * 0.25) / 365.0);
    const T_heat = daysForward > 0 ? T_cur : T_mid;
    const heatmap = spotShifts.map((sh) => {
      const sTarget = Number((spot * (1 + sh)).toFixed(2));
      const cells = ivShifts.map((ivSh) => {
        const sigTarget = Math.max(0.06, baseSigma * (1 + ivSh / 100.0));
        const res = priceCombo(sTarget, T_heat, sigTarget);
        return Math.round((res.val - entryCostPerShare) * 100 * contracts);
      });
      return { shiftPct: Math.round(sh * 100), spot: sTarget, cells };
    });

    return {
      entryCostDollars: Math.round(entryCostPerShare * 100 * contracts),
      curPnlDollars: Math.round((curState.val - entryCostPerShare) * 100 * contracts),
      greeks: {
        delta: (curState.delta * 100 * contracts).toFixed(1),
        gamma: (curState.gamma * 100 * contracts).toFixed(2),
        theta: (curState.theta * 100 * contracts).toFixed(1),
        vega: (curState.vega * 100 * contracts).toFixed(1),
      },
      gridPts,
      maxProfit,
      maxLoss,
      breakevens,
      popPct,
      heatmap,
      ivShifts,
      heatDteRem: Math.round(T_heat * 365),
    };
  }, [spot, baseSigma, strategy, longStrike, shortStrike, dte, daysForward, ivShockPct, contracts, step]);

  // SVG Chart dimensions
  const W = 680;
  const H = 260;
  const padL = 54;
  const padR = 20;
  const padT = 22;
  const padB = 30;
  const plotW = W - padL - padR;
  const plotH = H - padT - padB;

  const { gridPts } = evalPosition;
  const minS = gridPts[0]?.s || spot * 0.8;
  const maxS = gridPts[gridPts.length - 1]?.s || spot * 1.2;
  const allY = gridPts.flatMap((g) => [g.pnlExp, g.pnlCur]).concat([0]);
  const minY = Math.min(...allY) - 50;
  const maxY = Math.max(...allY) + 50;
  const spanY = Math.max(100, maxY - minY);

  const xOf = (sVal) => padL + ((sVal - minS) / Math.max(0.01, maxS - minS)) * plotW;
  const yOf = (yVal) => padT + ((maxY - yVal) / spanY) * plotH;
  const yZero = yOf(0);

  const pathExp = gridPts.map((g, i) => `${i === 0 ? 'M' : 'L'} ${xOf(g.s).toFixed(1)} ${yOf(g.pnlExp).toFixed(1)}`).join(' ');
  const pathCur = gridPts.map((g, i) => `${i === 0 ? 'M' : 'L'} ${xOf(g.s).toFixed(1)} ${yOf(g.pnlCur).toFixed(1)}`).join(' ');

  const refLevels = [
    { label: `Spot $${spot.toFixed(1)}`, s: spot, color: '#e2e8f0' },
    putWall ? { label: `PW $${putWall}`, s: Number(putWall), color: '#ef4444' } : null,
    callWall ? { label: `CW $${callWall}`, s: Number(callWall), color: '#10b981' } : null,
    zeroGamma ? { label: `Flip $${zeroGamma}`, s: Number(zeroGamma), color: '#fbbf24' } : null,
  ].filter((x) => x && x.s >= minS && x.s <= maxS);

  const fmtD = (v) => (v < 0 ? `-$${Math.abs(Math.round(v)).toLocaleString()}` : `+$${Math.round(v).toLocaleString()}`);

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '0.9rem' }}>
      {/* Strategy Picker & Controls */}
      <div className="pnl-sim-controls">
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.4rem', marginBottom: '0.65rem' }}>
          {['Bull Call Debit', 'Bull Put Credit', 'Bear Put Debit', 'Iron Condor', 'Calendar Spread', 'Long Call', 'Long Put'].map((st) => (
            <button
              key={st}
              type="button"
              className={`subtab-btn ${strategy === st ? 'active' : ''}`}
              onClick={() => applyStrategyDefaults(st)}
            >
              {st}
            </button>
          ))}
        </div>

        <div className="pnl-sim-inputs-grid">
          <label>
            <span>Long / Put Strike ($)</span>
            <input type="number" step={step} value={longStrike} onChange={(e) => setLongStrike(Number(e.target.value) || spot)} />
          </label>
          <label>
            <span>Short / Call Strike ($)</span>
            <input type="number" step={step} value={shortStrike} onChange={(e) => setShortStrike(Number(e.target.value) || spot)} />
          </label>
          <label>
            <span>DTE (Days): <b>{dte}d</b></span>
            <input type="range" min="7" max="90" value={dte} onChange={(e) => { const v = Number(e.target.value); setDte(v); if (daysForward > v) setDaysForward(v); }} />
          </label>
          <label>
            <span>Days Elapsed: <b>T+{daysForward}d</b></span>
            <input type="range" min="0" max={dte} value={daysForward} onChange={(e) => setDaysForward(Number(e.target.value))} />
          </label>
          <label>
            <span>IV Shock: <b style={{ color: ivShockPct < 0 ? '#f87171' : '#34d399' }}>{ivShockPct >= 0 ? `+${ivShockPct}` : ivShockPct}%</b> ({Math.max(5, atmIvPct + ivShockPct).toFixed(0)}%)</span>
            <input type="range" min="-40" max="40" value={ivShockPct} onChange={(e) => setIvShockPct(Number(e.target.value))} />
          </label>
          <label>
            <span>Contracts</span>
            <input type="number" min="1" max="50" value={contracts} onChange={(e) => setContracts(Math.max(1, Number(e.target.value) || 1))} />
          </label>
        </div>
      </div>

      {/* KPI Summary Cards */}
      <div className="pnl-sim-kpis">
        <div className="pnl-kpi">
          <small>{evalPosition.entryCostDollars >= 0 ? 'Net Debit Cost' : 'Net Credit Recv'}</small>
          <strong>${Math.abs(evalPosition.entryCostDollars).toLocaleString()}</strong>
        </div>
        <div className="pnl-kpi">
          <small>Max Profit (Grid)</small>
          <strong style={{ color: '#34d399' }}>+{Math.round(evalPosition.maxProfit).toLocaleString()}</strong>
        </div>
        <div className="pnl-kpi">
          <small>Max Risk (Grid)</small>
          <strong style={{ color: '#f87171' }}>{fmtD(evalPosition.maxLoss)}</strong>
        </div>
        <div className="pnl-kpi">
          <small>Breakeven(s)</small>
          <strong>{evalPosition.breakevens.length ? evalPosition.breakevens.map((b) => `$${b}`).join(' / ') : '—'}</strong>
        </div>
        <div className="pnl-kpi">
          <small>Est. POP</small>
          <strong style={{ color: '#38bdf8' }}>{evalPosition.popPct}%</strong>
        </div>
        <div className="pnl-kpi">
          <small>Net Greeks (Δ / Γ / Θ / ν)</small>
          <strong style={{ fontSize: '0.78rem', fontFamily: 'monospace' }}>
            {evalPosition.greeks.delta} / {evalPosition.greeks.gamma} / {evalPosition.greeks.theta} / {evalPosition.greeks.vega}
          </strong>
        </div>
      </div>

      {/* Payoff Curve SVG with Dealer Wall Markers */}
      <div style={{ background: '#070d19', border: '1px solid rgba(148,163,184,0.18)', borderRadius: '10px', padding: '0.65rem' }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.75rem', color: '#94a3b8', marginBottom: '4px' }}>
          <span>Payoff Curve — <b style={{ color: '#38bdf8' }}>Solid: T+{daysForward}d (IV {Math.max(5, atmIvPct + ivShockPct).toFixed(0)}%)</b> · <b style={{ color: '#cbd5e1' }}>Dashed: At Expiration</b></span>
          <span>Live Sim P&amp;L at Spot: <b style={{ color: evalPosition.curPnlDollars >= 0 ? '#34d399' : '#f87171' }}>{fmtD(evalPosition.curPnlDollars)}</b></span>
        </div>
        <svg viewBox={`0 0 ${W} ${H}`} style={{ width: '100%', height: 'auto', display: 'block' }}>
          <line x1={padL} y1={yZero} x2={W - padR} y2={yZero} stroke="rgba(148,163,184,0.45)" strokeWidth="1" />
          <text x={padL - 6} y={yZero + 3} textAnchor="end" fill="#94a3b8" fontSize="10">$0</text>
          <text x={padL - 6} y={padT + 8} textAnchor="end" fill="#34d399" fontSize="10">{fmtD(maxY - 50)}</text>
          <text x={padL - 6} y={H - padB} textAnchor="end" fill="#f87171" fontSize="10">{fmtD(minY + 50)}</text>

          {refLevels.map((lv, i) => {
            const lx = xOf(lv.s);
            return (
              <g key={i}>
                <line x1={lx} y1={padT} x2={lx} y2={H - padB} stroke={lv.color} strokeWidth="1" strokeDasharray="3 3" opacity="0.7" />
                <text x={lx} y={padT - 6} textAnchor="middle" fill={lv.color} fontSize="9.5" fontWeight="700">{lv.label}</text>
              </g>
            );
          })}

          <path d={pathExp} fill="none" stroke="#94a3b8" strokeWidth="1.6" strokeDasharray="5 3" />
          <path d={pathCur} fill="none" stroke="#38bdf8" strokeWidth="2.4" />

          {[minS, spot, maxS].map((sv, i) => (
            <text key={i} x={xOf(sv)} y={H - 8} textAnchor="middle" fill="#64748b" fontSize="10">${sv.toFixed(1)}</text>
          ))}
        </svg>
      </div>

      {/* Spot x IV Crush P&L Heatmap Table */}
      <div style={{ background: 'rgba(15,23,42,0.7)', border: '1px solid rgba(148,163,184,0.18)', borderRadius: '10px', padding: '0.75rem' }}>
        <div style={{ fontSize: '0.78rem', fontWeight: 700, color: '#cbd5e1', marginBottom: '0.45rem' }}>
          Spot × IV Shock P&amp;L Stress Matrix ({evalPosition.heatDteRem}d remaining)
        </div>
        <table className="pnl-heatmap-table">
          <thead>
            <tr>
              <th>Spot Move</th>
              {evalPosition.ivShifts.map((ivs) => (
                <th key={ivs}>IV {ivs >= 0 ? `+${ivs}%` : `${ivs}%`}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {evalPosition.heatmap.map((row) => (
              <tr key={row.shiftPct}>
                <td style={{ fontFamily: 'monospace', fontWeight: 700, color: row.shiftPct === 0 ? '#fbbf24' : '#cbd5e1' }}>
                  {row.shiftPct >= 0 ? `+${row.shiftPct}%` : `${row.shiftPct}%`} (${row.spot})
                </td>
                {row.cells.map((val, cIdx) => {
                  const alpha = Math.min(0.45, Math.abs(val) / Math.max(200, Math.abs(evalPosition.maxProfit || 500)) * 0.4);
                  const bg = val >= 0 ? `rgba(16, 185, 129, ${Math.max(0.08, alpha)})` : `rgba(239, 68, 68, ${Math.max(0.08, alpha)})`;
                  return (
                    <td key={cIdx} style={{ background: bg, color: val >= 0 ? '#6ee7b7' : '#fca5a5', fontFamily: 'monospace', fontWeight: 700 }}>
                      {fmtD(val)}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
