/**
 * Pure quantitative intelligence engine for Market Health & Macro Studio
 * (Breadth, Vol/Cred, and Macro Lab).
 *
 * Computes live Warnings, Buy/Sell Triggers, 1Y Empirical SPY Forward-Return
 * Edges directly from the 252-day historical series, and Contrarian Views.
 */

const safeNum = (v, fallback = 0) => {
  const n = Number(v);
  return Number.isFinite(n) ? n : fallback;
};

const fmtPct = (v, digits = 2) => {
  if (!Number.isFinite(v)) return '—';
  return `${v >= 0 ? '+' : ''}${v.toFixed(digits)}%`;
};

const fmtVal = (v, digits = 1, suffix = '') => {
  if (!Number.isFinite(v)) return '—';
  return `${v.toFixed(digits)}${suffix}`;
};

/**
 * Format English ordinal suffix accurately (1st, 2nd, 3rd, 11th, 21st, 81st...).
 */
export function fmtOrdinal(value) {
  const n = Math.round(safeNum(value, 0));
  const abs = Math.abs(n);
  const mod100 = abs % 100;
  if (mod100 >= 11 && mod100 <= 13) return `${n}th`;
  const mod10 = abs % 10;
  if (mod10 === 1) return `${n}st`;
  if (mod10 === 2) return `${n}nd`;
  if (mod10 === 3) return `${n}rd`;
  return `${n}th`;
}

/**
 * Dynamically compute 10D & 20D SPY forward returns & win rates across
 * historical_data for any empirical predicate. Never invents synthetic stats.
 */
export function computeHistoricalEdge(allHist = [], predicateFn, { minGap = 1 } = {}) {
  if (!Array.isArray(allHist) || allHist.length < 12 || typeof predicateFn !== 'function') {
    return { totalHits: 0, n10: 0, avg10: null, wr10: null, n20: 0, avg20: null, wr20: null };
  }

  let totalHits = 0;
  let lastHitIdx = -999;
  const r10 = [];
  const r20 = [];

  for (let i = 0; i < allHist.length; i += 1) {
    const bar = allHist[i];
    if (!bar) continue;
    const spy0 = Number(bar.spy);
    if (!Number.isFinite(spy0) || spy0 <= 0) continue;

    if (!predicateFn(bar, i, allHist)) continue;
    if (i - lastHitIdx < minGap) continue;
    lastHitIdx = i;
    totalHits += 1;

    if (i + 10 < allHist.length) {
      const spy10 = Number(allHist[i + 10]?.spy);
      if (Number.isFinite(spy10) && spy10 > 0) {
        r10.push(((spy10 / spy0) - 1) * 100);
      }
    }
    if (i + 20 < allHist.length) {
      const spy20 = Number(allHist[i + 20]?.spy);
      if (Number.isFinite(spy20) && spy20 > 0) {
        r20.push(((spy20 / spy0) - 1) * 100);
      }
    }
  }

  const avg = (arr) => (arr.length ? arr.reduce((s, x) => s + x, 0) / arr.length : null);
  const wr = (arr) => (arr.length ? (arr.filter((x) => x > 0).length / arr.length) * 100 : null);

  return {
    totalHits,
    n10: r10.length,
    avg10: avg(r10),
    wr10: wr(r10),
    n20: r20.length,
    avg20: avg(r20),
    wr20: wr(r20),
  };
}

function formatEdgeText(edge, label = '1Y SPY Edge') {
  if (!edge || edge.totalHits === 0) {
    return `${label}: 0 obs in 1Y sample`;
  }
  const p10 = edge.n10 > 0
    ? `10D ${fmtPct(edge.avg10, 2)} (${Math.round(edge.wr10)}% WR, n=${edge.n10})`
    : `10D pending (hits=${edge.totalHits})`;
  const p20 = edge.n20 > 0
    ? `20D ${fmtPct(edge.avg20, 2)} (${Math.round(edge.wr20)}% WR, n=${edge.n20})`
    : `20D pending (hits=${edge.totalHits})`;
  return `${label}: ${p10} · ${p20}`;
}

function getDeltaPct(allHist, field, lookback = 20) {
  if (!Array.isArray(allHist) || allHist.length < 2) return null;
  const last = Number(allHist[allHist.length - 1]?.[field]);
  const prevIdx = Math.max(0, allHist.length - 1 - lookback);
  const prev = Number(allHist[prevIdx]?.[field]);
  if (!Number.isFinite(last) || !Number.isFinite(prev) || prev === 0) return null;
  return ((last / prev) - 1) * 100;
}

/**
 * ---------------------------------------------------------------------------
 * 1. BREADTH INTELLIGENCE BUILDER
 * ---------------------------------------------------------------------------
 */
export function buildBreadthIntelligence(curr = {}, allHist = []) {
  const lastBar = allHist.length ? allHist[allHist.length - 1] : {};
  const prevBar = allHist.length > 1 ? allHist[allHist.length - 2] : {};
  const fiveAgoBar = allHist.length > 5 ? allHist[allHist.length - 6] : prevBar;

  const score = safeNum(curr.score_value ?? lastBar.score, 50);
  const p20 = safeNum(lastBar.pct_above_20 ?? curr.pct_above_20_value, 50);
  const p50 = safeNum(curr.pct_above_50_value ?? lastBar.pct_above_50, 50);
  const p200 = safeNum(curr.pct_above_200_value ?? lastBar.pct_above_200, 50);

  const mco = safeNum(curr.mco_value ?? lastBar.mco, 0);
  const prevMco = safeNum(prevBar.mco, mco);
  const mco5dDelta = mco - safeNum(fiveAgoBar.mco, mco);

  const summation = safeNum(curr.summation_index_val ?? lastBar.summation_index, 0);
  const prevSummation = safeNum(prevBar.summation_index, summation);
  const zbt = safeNum(curr.zbt_val ?? lastBar.zbt, 50);
  const recent10 = allHist.slice(-10);
  const zbtMin10d = recent10.length
    ? Math.min(...recent10.map((b) => safeNum(b.zbt, zbt)))
    : zbt;

  const adv = safeNum(curr.advances_count, 0);
  const dec = safeNum(curr.declines_count, 0);
  const adRatio = safeNum(curr.adv_dec_ratio, dec > 0 ? adv / dec : 1);
  const upVol = safeNum(curr.up_vol_pct ?? lastBar.up_vol_pct, 50);
  const nh = safeNum(lastBar.new_highs ?? lastBar.nh, 0);
  const nl = safeNum(lastBar.new_lows ?? lastBar.nl, 0);
  const nhNlMa10 = safeNum(curr.nhnl_10d_ma ?? lastBar.nhnl_10 ?? lastBar.nh_nl_ma10, 0);
  const trin10 = safeNum(curr.trin_10_val ?? lastBar.trin_10, 1.0);
  const breadthMacd = safeNum(lastBar.hist_p50 ?? lastBar.breadth_macd, 0);
  const prevBreadthMacd = safeNum(prevBar.hist_p50 ?? prevBar.breadth_macd, breadthMacd);

  const rspSpy20d = getDeltaPct(allHist, 'rsp_spy_ratio', 20) ?? getDeltaPct(allHist, 'rsp_spy', 20);
  const qqqSpy20d = getDeltaPct(allHist, 'qqq_spy_ratio', 20) ?? getDeltaPct(allHist, 'qqq_spy', 20);
  const smhSpy20d = getDeltaPct(allHist, 'smh_spy_ratio', 20) ?? getDeltaPct(allHist, 'smh_spy', 20);
  const xlyXlp20d = getDeltaPct(allHist, 'xly_xlp_ratio', 20) ?? getDeltaPct(allHist, 'xly_xlp', 20);

  // Headline verdict reconciling structural damage vs short-term breadth thrust
  let headline;
  if (p50 < 40 && mco > 0) {
    headline = {
      badge: 'WASHED-OUT THRUST PIVOT',
      color: '#fbbf24',
      summary: `Structural breadth remains damaged (${p50.toFixed(1)}% >50 SMA), but short-term buying thrust is firing (MCO ${mco >= 0 ? `+${mco.toFixed(0)}` : mco.toFixed(0)}, ${upVol.toFixed(0)}% UpVol). Historically marks early counter-trend bottoms before >50 SMA reclaims 50%.`,
    };
  } else if (p50 >= 62 && mco > 0) {
    headline = {
      badge: 'BROAD BULL EXPANSION',
      color: '#00E676',
      summary: `Broad participation across caps (${p50.toFixed(1)}% >50 SMA, ${p200.toFixed(1)}% >200 SMA) with positive McClellan momentum (+${mco.toFixed(0)}) supporting trend-following breakouts.`,
    };
  } else if (p50 >= 74 || mco >= 420) {
    headline = {
      badge: 'OVERBOUGHT BREADTH CLIMAX',
      color: '#ff3366',
      summary: `Participation is stretched (${p50.toFixed(1)}% >50 SMA, MCO +${mco.toFixed(0)}). Elevated risk of digestion or mean-reversion pullback if UpVol cools.`,
    };
  } else if (p50 < 40 && mco <= 0) {
    headline = {
      badge: 'STRUCTURAL DISTRIBUTION',
      color: '#ff3366',
      summary: `Both intermediate breadth (${p50.toFixed(1)}% >50 SMA) and MCO velocity (${mco.toFixed(0)}) point down. Capital preservation dominates until MCO hooks up.`,
    };
  } else {
    headline = {
      badge: 'ROTATIONAL CHOP REGIME',
      color: '#38bdf8',
      summary: `Mixed internals (${p50.toFixed(1)}% >50 SMA, MCO ${mco >= 0 ? `+${mco.toFixed(0)}` : mco.toFixed(0)}). Favor leading sector relative strength over broad beta.`,
    };
  }

  // Breadth internals strip
  const zbtGap = Math.max(0, 61.5 - zbt);
  const internalsStrip = [
    {
      label: '>20 / >50 / >200 SMA',
      value: `${p20.toFixed(0)}% · ${p50.toFixed(0)}% · ${p200.toFixed(0)}%`,
      tone: p50 >= 50 ? 'emerald' : p50 < 35 ? 'crimson' : 'amber',
    },
    {
      label: 'SUMMATION INDEX',
      value: `${summation >= 0 ? '+' : ''}${Math.round(summation).toLocaleString()}`,
      tone: summation >= 0 ? 'emerald' : summation > prevSummation ? 'amber' : 'crimson',
    },
    {
      label: '10D NH-NL MA',
      value: `${nhNlMa10 >= 0 ? '+' : ''}${Math.round(nhNlMa10).toLocaleString()} (${nh}/${nl})`,
      tone: nhNlMa10 >= 0 ? 'emerald' : nh > nl ? 'amber' : 'crimson',
    },
    {
      label: 'ZWEIG 10D THRUST',
      value: zbt >= 61.5 ? `${zbt.toFixed(1)}% FIRING` : `${zbt.toFixed(1)}% (-${zbtGap.toFixed(1)}%)`,
      tone: zbt >= 61.5 ? 'emerald' : zbtMin10d < 40 && zbt >= 48 ? 'amber' : 'slate',
    },
    {
      label: 'TRIN 10D · UPVOL',
      value: `${trin10.toFixed(2)} · ${upVol.toFixed(0)}%`,
      tone: upVol >= 75 ? 'emerald' : upVol <= 25 ? 'crimson' : 'cyan',
    },
    {
      label: 'RSP/SPY 20D REL',
      value: rspSpy20d != null ? fmtPct(rspSpy20d, 2) : '—',
      tone: rspSpy20d == null ? 'slate' : rspSpy20d >= 0 ? 'emerald' : 'crimson',
    },
  ];

  // Warnings
  const warnings = [];
  if (p50 < 45 || p200 < 45) {
    warnings.push({
      severity: p50 < 35 ? 'CRITICAL' : 'WARNING',
      title: 'Sub-50% Structural Waterline',
      metric: `${p50.toFixed(1)}% >50d · ${p200.toFixed(1)}% >200d`,
      detail: 'Majority of US stocks remain below key moving averages. Bounces stay tactical until >50 SMA reclaims 50%.',
    });
  }
  if (summation < -1500 || nhNlMa10 < -500) {
    warnings.push({
      severity: summation < -5000 ? 'CRITICAL' : 'WARNING',
      title: 'Intermediate Breadth Drag',
      metric: `Sum ${Math.round(summation).toLocaleString()} · 10D NH-NL ${Math.round(nhNlMa10).toLocaleString()}`,
      detail: summation > prevSummation
        ? 'Cumulated breadth remains deeply negative, though Summation ticked higher today (early healing).'
        : 'Accumulated breadth and trailing net new lows continue deteriorating beneath index headlines.',
    });
  }
  if (rspSpy20d != null && qqqSpy20d != null && rspSpy20d < -0.5 && qqqSpy20d > 0.3) {
    warnings.push({
      severity: 'WARNING',
      title: 'Narrow Cap-Weight Divergence',
      metric: `RSP/SPY ${fmtPct(rspSpy20d, 1)} vs QQQ/SPY ${fmtPct(qqqSpy20d, 1)}`,
      detail: 'Mega-cap tech is carrying cap-weighted indexes while the average equal-weight stock lags.',
    });
  } else if (xlyXlp20d != null && xlyXlp20d < -1.5) {
    warnings.push({
      severity: 'WARNING',
      title: 'Defensive Cyclical Tilt',
      metric: `XLY/XLP 20D ${fmtPct(xlyXlp20d, 1)}`,
      detail: 'Staples outperforming Discretionary over 20 sessions — institutional risk appetite remains guarded.',
    });
  }
  if (p50 >= 74 || mco >= 420 || trin10 <= 0.72) {
    warnings.push({
      severity: 'WARNING',
      title: 'Overbought Euphoria / Climax',
      metric: `>50d ${p50.toFixed(0)}% · MCO ${mco.toFixed(0)} · TRIN ${trin10.toFixed(2)}`,
      detail: 'Buying pressure is statistically extended; trim chasing and tighten trailing stops.',
    });
  }
  if (curr.hindenburg_active || curr.titanic_active) {
    warnings.push({
      severity: 'CRITICAL',
      title: 'Cluster Crash Bell Active',
      metric: `${curr.hindenburg_active ? 'HINDENBURG' : ''}${curr.hindenburg_active && curr.titanic_active ? ' + ' : ''}${curr.titanic_active ? 'TITANIC' : ''}`,
      detail: 'Split-market new-high/new-low cluster triggered; enforce strict stop discipline and raise cash hedges.',
    });
  } else {
    warnings.push({
      severity: 'CLEAR',
      title: 'Crash-Bell Cluster Clear',
      metric: 'HINDENBURG OFF · TITANIC OFF',
      detail: 'No split-tape distribution cluster active across NYSE/NASDAQ internals.',
    });
  }

  // Empirical 1Y Edges for Breadth Signals
  const mcoCrossEdge = computeHistoricalEdge(
    allHist,
    (b, idx, arr) => idx > 0 && safeNum(b.mco) > 0 && safeNum(arr[idx - 1]?.mco) <= 0,
    { minGap: 3 },
  );
  const zbtRecoverEdge = computeHistoricalEdge(
    allHist,
    (b, idx, arr) => {
      const win = arr.slice(Math.max(0, idx - 9), idx + 1);
      const min10 = win.length ? Math.min(...win.map((x) => safeNum(x.zbt, 50))) : 50;
      return min10 < 40 && safeNum(b.zbt) >= 48;
    },
    { minGap: 5 },
  );
  const upVolThrustEdge = computeHistoricalEdge(
    allHist,
    (b) => safeNum(b.mco) > 100 && safeNum(b.trin_10, 1.0) <= 1.05,
    { minGap: 3 },
  );
  const nhOverNlEdge = computeHistoricalEdge(
    allHist,
    (b, idx, arr) => {
      const ch = safeNum(b.new_highs ?? b.nh);
      const cl = safeNum(b.new_lows ?? b.nl);
      const ph = safeNum(arr[idx - 1]?.new_highs ?? arr[idx - 1]?.nh);
      const pl = safeNum(arr[idx - 1]?.new_lows ?? arr[idx - 1]?.nl);
      return idx > 0 && ch > cl && ph <= pl;
    },
    { minGap: 3 },
  );

  // Buy / Sell Signal Matrix
  const signals = [
    {
      action: mco > 0 && prevMco <= 0 ? 'BUY' : mco > 50 && mco5dDelta > 200 ? 'BUY' : mco < -200 && mco < prevMco ? 'SELL' : mco > 420 && mco < prevMco ? 'SELL' : 'WATCH',
      name: 'McClellan Oscillator (MCO)',
      reading: `MCO ${mco >= 0 ? `+${mco.toFixed(0)}` : mco.toFixed(0)} (${mco5dDelta >= 0 ? `+${Math.round(mco5dDelta)}` : Math.round(mco5dDelta)} 5D)`,
      rule: mco > 0 ? 'Bullish above 0 (+50D surge); Sell on rollover > +420 or break < -50' : 'Bearish below 0; Buy hook above -250 or zero-line reclaim',
      edgeText: formatEdgeText(mcoCrossEdge, '1Y MCO>0 Cross'),
    },
    {
      action: zbt >= 61.5 && zbtMin10d < 40 ? 'BUY' : zbtMin10d < 40 && zbt >= 48 ? 'WATCH' : zbt < 38 ? 'SELL' : 'NEUTRAL',
      name: 'Zweig Breadth Thrust (ZBT)',
      reading: `${zbt.toFixed(1)}% (10D min ${zbtMin10d.toFixed(1)}%)`,
      rule: zbt >= 61.5
        ? 'Thrust Confirmed (≥61.5% within 10D from <40%)'
        : `Needs +${zbtGap.toFixed(1)}% to hit 61.5% thrust trigger before 10D window expires`,
      edgeText: formatEdgeText(zbtRecoverEdge, '1Y ZBT Rebound'),
    },
    {
      action: upVol >= 78 && adRatio >= 2.5 ? 'BUY' : upVol <= 22 ? 'SELL' : 'NEUTRAL',
      name: 'Institutional Volume Demand',
      reading: `UpVol ${upVol.toFixed(1)}% · A/D ${adRatio.toFixed(2)}:1`,
      rule: upVol >= 78 ? 'Institutional accumulation day (≥78% UpVol + ≥2.5x A/D)' : upVol <= 22 ? 'Liquidation day (≤22% UpVol)' : 'Normal tape — awaiting ≥78% demand thrust',
      edgeText: formatEdgeText(upVolThrustEdge, '1Y MCO>100 & TRIN≤1.05'),
    },
    {
      action: nh > nl && nhNlMa10 > 0 ? 'BUY' : nh > nl && nhNlMa10 <= 0 ? 'WATCH' : nl > nh * 1.4 ? 'SELL' : 'NEUTRAL',
      name: 'New Highs vs Lows Pivot',
      reading: `NH ${nh} / NL ${nl} (MA10 ${Math.round(nhNlMa10).toLocaleString()})`,
      rule: nh > nl
        ? (nhNlMa10 > 0 ? 'Confirmed leadership expansion' : 'Daily NH > NL turn; needs positive 10D MA crossover')
        : 'New Lows expanding; avoid breakouts',
      edgeText: formatEdgeText(nhOverNlEdge, '1Y NH>NL Flip'),
    },
  ];

  // Contrarian View
  let rawContra = 50;
  if (p50 <= 25) rawContra += 24;
  else if (p50 <= 35) rawContra += 16;
  else if (p50 >= 75) rawContra -= 24;
  else if (p50 >= 65) rawContra -= 14;

  if (score <= 20) rawContra += 14;
  else if (score <= 35) rawContra += 8;
  else if (score >= 80) rawContra -= 14;

  if (p200 <= 32) rawContra += 8;
  else if (p200 >= 75) rawContra -= 8;

  if (mco > 0 && p50 < 38) rawContra += 8; // classic washout pivot boost
  if (trin10 >= 1.25) rawContra += 6;
  else if (trin10 <= 0.72) rawContra -= 6;

  const contraScore = Math.max(5, Math.min(96, Math.round(rawContra)));
  const isBullWashout = contraScore >= 65;
  const isBearCrowd = contraScore <= 35;

  const contrarianEdge = isBullWashout
    ? computeHistoricalEdge(allHist, (b) => safeNum(b.pct_above_50) < 35, { minGap: 3 })
    : isBearCrowd
      ? computeHistoricalEdge(allHist, (b) => safeNum(b.pct_above_50) > 65, { minGap: 3 })
      : computeHistoricalEdge(allHist, (b) => safeNum(b.pct_above_50) >= 40 && safeNum(b.pct_above_50) <= 60, { minGap: 5 });

  const contrarian = {
    score: contraScore,
    label: isBullWashout
      ? 'CONTRARIAN BULLISH WASHOUT'
      : isBearCrowd
        ? 'CONTRARIAN BEARISH CROWDING'
        : 'NO CROWD EXTREME',
    color: isBullWashout ? '#00E676' : isBearCrowd ? '#ff3366' : '#38bdf8',
    thesis: isBullWashout
      ? `Bearish sentiment & washed-out internals (${p50.toFixed(1)}% >50d, Health ${score.toFixed(1)}) create asymmetric upside once MCO turns positive (+${mco.toFixed(0)} today) and Breadth MACD (${breadthMacd >= prevBreadthMacd ? 'rising' : 'flattening'}) curls up.`
      : isBearCrowd
        ? `Crowded optimism (${p50.toFixed(1)}% >50d, Health ${score.toFixed(1)}) leaves minimal dry powder on the sidelines — forward 20D index returns compress sharply when >65% of stocks are already above 50d.`
        : `Breadth positioning is mid-range (${p50.toFixed(1)}% >50d). Contrarian mean-reversion edge is weak; trade sector rotation (${smhSpy20d != null && smhSpy20d >= 0 ? 'SMH leading' : 'selective quality'}).`,
    edgeText: formatEdgeText(
      contrarianEdge,
      isBullWashout ? '1Y >50 SMA <35% Edge' : isBearCrowd ? '1Y >50 SMA >65% Edge' : '1Y Mid-Range Edge',
    ),
    confirmTrigger: isBullWashout
      ? `Hold MCO > 0, push ZBT ${zbt.toFixed(1)}% → ≥61.5%, and reclaim >50 SMA > 45%.`
      : isBearCrowd
        ? 'Wait for healthy reset toward 45–50% >50 SMA before adding gross exposure.'
        : 'Await either <35% >50 SMA washout or ≥62% broad thrust breakout.',
    invalidateTrigger: isBullWashout
      ? 'MCO rolls back below -50 with <25% UpVol & expanding New Lows.'
      : isBearCrowd
        ? 'Sustained 80%+ UpVol follow-through keeping >50 SMA above 70%.'
        : 'High-volume breakdown below 38% >50 SMA.',
    tickers: isBullWashout
      ? ['SPY', 'QQQ', 'RSP', 'IWM', 'SMH']
      : isBearCrowd
        ? ['XLP', 'XLU', 'XLV', 'SHY']
        : ['QQQ', 'XLK', 'XLF', 'XLI'],
  };

  return { headline, internalsStrip, warnings, signals, contrarian };
}

/**
 * ---------------------------------------------------------------------------
 * 2. VOL / CREDIT INTELLIGENCE BUILDER
 * ---------------------------------------------------------------------------
 */
export function buildVolCreditIntelligence(curr = {}, allHist = []) {
  const lastBar = allHist.length ? allHist[allHist.length - 1] : {};
  const prevBar = allHist.length > 1 ? allHist[allHist.length - 2] : {};
  const pct1y = curr.percentiles_1y || {};

  const vix = safeNum(curr.vix_value ?? lastBar.vix, 18);
  const vix3m = safeNum(curr.vix3m_value ?? lastBar.vix3m, vix);
  const vixRatio = safeNum(curr.vix_ratio, vix3m > 0 ? vix / vix3m : 1);
  const prevVix = safeNum(prevBar.vix, vix);
  const vix1dChg = prevVix > 0 ? ((vix / prevVix) - 1) * 100 : 0;
  const vixBbUpper = safeNum(lastBar.vix_upper_bb ?? lastBar.vix_bb_upper, vix * 1.15);
  const vixPct = safeNum(pct1y.vix, 50);

  const move = safeNum(curr.move_val ?? lastBar.move, 90);
  const movePct = safeNum(pct1y.move, 50);

  const hygRatio = safeNum(curr.hyg_ratio_val ?? lastBar.hyg_ratio, 0.85);
  const prevHygRatio = safeNum(prevBar.hyg_ratio, hygRatio);
  const hygZ = safeNum(curr.hyg_zscore_val ?? lastBar.hyg_zscore ?? lastBar.hyg_z, 0);
  const prevHygZ = safeNum(prevBar.hyg_zscore ?? prevBar.hyg_z, hygZ);
  const hygPct = safeNum(pct1y.hyg_ratio, 50);

  const tnx = safeNum(curr.tnx_val ?? lastBar.tnx, 4.5);
  const irx = safeNum(curr.irx_val ?? lastBar.irx, 4.0);
  const ycBps = safeNum(curr.yield_curve_bps, Math.round((tnx - irx) * 100));
  const usdjpy = safeNum(curr.usdjpy_val ?? lastBar.jpy ?? lastBar.usdjpy, 152);
  const usdjpyPct = safeNum(pct1y.usdjpy, 50);
  const cotNet = safeNum(curr.cot_net_val ?? lastBar.cot_net, 0);
  const cotPct = safeNum(pct1y.cot_net, 50);

  let headline;
  if (hygZ <= -1.5 && vix1dChg <= -6) {
    headline = {
      badge: 'CREDIT STRESS DIVERGENCE · VOL PIVOT',
      color: '#fbbf24',
      summary: `VIX is crushing (${fmtPct(vix1dChg, 1)} 1D to ${vix.toFixed(2)}) which sparks tactical equity rebounds, BUT High-Yield credit (${hygZ.toFixed(2)}σ, ${fmtOrdinal(hygPct)} 1Y%) has NOT confirmed yet. Scale only as credit stabilizes.`,
    };
  } else if (vixRatio > 1.02 || (vix > 28 && hygZ <= -1.5)) {
    headline = {
      badge: 'SYSTEMIC VOL & CREDIT STRESS',
      color: '#ff3366',
      summary: `Backwardation (${vixRatio.toFixed(2)}x) + stressed credit (${hygZ.toFixed(2)}σ) signals institutional hedging demand. Preserve liquidity until VIX/VIX3M slips < 0.97x.`,
    };
  } else if (vix < 14 && hygZ > 0.3 && move < 85) {
    headline = {
      badge: 'CALM EXPANSION · CHEAP HEDGES',
      color: '#00E676',
      summary: `Benign equity vol (VIX ${vix.toFixed(2)}), calm Treasury vol (MOVE ${move.toFixed(0)}), and supportive HYG spreads (+${hygZ.toFixed(2)}σ) support carry & trend trades — cheap downside put protection.`,
    };
  } else {
    headline = {
      badge: 'MIXED CROSS-ASSET VOLATILITY',
      color: '#38bdf8',
      summary: `VIX ${vix.toFixed(2)} (${vixRatio.toFixed(2)}x term) alongside MOVE ${move.toFixed(0)} and HYG Z ${hygZ >= 0 ? `+${hygZ.toFixed(2)}` : hygZ.toFixed(2)}σ. Track rate-vol & credit spread confirmation before sizing up.`,
    };
  }

  // Warnings
  const warnings = [];
  if (hygZ <= -1.5) {
    warnings.push({
      severity: 'CRITICAL',
      title: 'High-Yield Credit Stress Alert',
      metric: `HYG/IEF ${hygRatio.toFixed(3)} · Z ${hygZ.toFixed(2)}σ (${fmtOrdinal(hygPct)} 1Y%)`,
      detail: hygZ <= prevHygZ
        ? 'Junk bond spreads sit in bottom 1Y decile and weakened again — equities rarely sustain rallies without credit confirmation.'
        : 'Junk bond spreads remain deeply stressed (-1.5σ+) even after slight stabilization; keep position size disciplined.',
    });
  } else if (hygZ <= -0.75) {
    warnings.push({
      severity: 'WARNING',
      title: 'Credit Spread Tightness Fading',
      metric: `HYG/IEF Z ${hygZ.toFixed(2)}σ`,
      detail: 'Credit appetite is below its 126D average; watch -1.5σ breakdown threshold.',
    });
  } else {
    warnings.push({
      severity: 'CLEAR',
      title: 'Credit Spreads Healthy',
      metric: `HYG/IEF ${hygRatio.toFixed(3)} (${hygZ >= 0 ? `+${hygZ.toFixed(2)}` : hygZ.toFixed(2)}σ)`,
      detail: 'Corporate credit spreads confirm risk appetite with zero systemic funding stress.',
    });
  }

  if (move >= 90) {
    const moveEdge = computeHistoricalEdge(allHist, (b) => safeNum(b.move) > 90, { minGap: 3 });
    warnings.push({
      severity: move >= 115 ? 'CRITICAL' : 'WARNING',
      title: 'Elevated Treasury Volatility (MOVE)',
      metric: `MOVE ${move.toFixed(1)} (${fmtOrdinal(movePct)} 1Y%)`,
      detail: `Rate vol >90 tightens collateral haircuts (${moveEdge.n20 > 0 ? `1Y SPY 20D avg ${fmtPct(moveEdge.avg20, 2)}, ${Math.round(moveEdge.wr20)}% WR, n=${moveEdge.n20}` : 'elevated cross-asset drag'}).`,
    });
  } else {
    warnings.push({
      severity: 'CLEAR',
      title: 'Treasury Volatility Benign',
      metric: `MOVE ${move.toFixed(1)}`,
      detail: 'Rates volatility is anchored below 90, limiting collateral & VaR shocks.',
    });
  }

  if (vixRatio >= 0.97) {
    warnings.push({
      severity: vixRatio > 1.02 ? 'CRITICAL' : 'WARNING',
      title: vixRatio > 1.0 ? 'VIX Term Backwardation Active' : 'Cusp of VIX Backwardation',
      metric: `VIX/VIX3M ${vixRatio.toFixed(2)}x (VIX ${vix.toFixed(1)} vs 3M ${vix3m.toFixed(1)})`,
      detail: 'Spot fear matches/exceeds 3-month vol — dealer hedging flows stay two-way until ratio clears back < 0.96x.',
    });
  }

  if (usdjpy >= 157 || tnx >= 4.75) {
    warnings.push({
      severity: 'WARNING',
      title: tnx >= 4.75 && usdjpy >= 157 ? '10Y Rate Ceiling & Yen Carry Zone' : tnx >= 4.75 ? '10Y Yield Valuation Ceiling' : 'USD/JPY BoJ Carry Risk',
      metric: `10Y ${tnx.toFixed(2)}% · USD/JPY ${usdjpy.toFixed(2)} (${fmtOrdinal(usdjpyPct)})`,
      detail: `10Y approaching 5.00% multiple ceiling while USD/JPY near 160 carries acute BoJ/carry-unwind headline risk.`,
    });
  }

  // Empirical 1Y Edges
  const vixSpikeEdge = computeHistoricalEdge(allHist, (b) => safeNum(b.vix) >= 22, { minGap: 3 });
  const vixTermStressEdge = computeHistoricalEdge(
    allHist,
    (b) => safeNum(b.vix3m) > 0 && (safeNum(b.vix) / safeNum(b.vix3m)) >= 0.98,
    { minGap: 3 },
  );
  const hygHealthyEdge = computeHistoricalEdge(allHist, (b) => safeNum(b.hyg_zscore ?? b.hyg_z) > 0.5, { minGap: 3 });
  const cotBullEdge = computeHistoricalEdge(allHist, (b) => safeNum(b.cot_net) > 25000, { minGap: 3 });

  const signals = [
    {
      action: vix >= 20 && vix1dChg <= -6 ? 'BUY' : vixRatio > 1.05 ? 'SELL' : vix < 13.5 ? 'SELL' : 'WATCH',
      name: 'VIX Mean-Reversion / Vol Crush',
      reading: `VIX ${vix.toFixed(2)} (${fmtPct(vix1dChg, 1)} 1D, BB ${vixBbUpper.toFixed(1)})`,
      rule: vix >= 20 && vix1dChg <= -6
        ? 'Volatility crush firing after spike — mechanical dealer vanna/charm tailwind'
        : 'Buy when VIX >20 rolls down ≥6% or re-enters 2σ BB; Trim below 13.5 complacency',
      edgeText: formatEdgeText(vixSpikeEdge, '1Y VIX ≥22 Edge'),
    },
    {
      action: vixRatio < 0.95 && vix < 22 ? 'BUY' : vixRatio >= 1.02 ? 'SELL' : 'WATCH',
      name: 'VIX / VIX3M Contango Gate',
      reading: `${vixRatio.toFixed(2)}x (${vix.toFixed(1)} / ${vix3m.toFixed(1)})`,
      rule: vixRatio >= 0.97
        ? 'On backwardation cusp — full risk-on confirmation triggers once ratio clears < 0.96x'
        : 'Healthy contango structure supporting systematic equity carry',
      edgeText: formatEdgeText(vixTermStressEdge, '1Y Term ≥0.98x Edge'),
    },
    {
      action: hygZ >= 0.2 ? 'BUY' : hygZ <= -1.5 && hygRatio <= prevHygRatio ? 'SELL' : 'WATCH',
      name: 'HYG/IEF Credit Confirmation',
      reading: `${hygZ >= 0 ? `+${hygZ.toFixed(2)}` : hygZ.toFixed(2)}σ (${fmtOrdinal(hygPct)} 1Y%)`,
      rule: hygZ < -1.0
        ? `Credit lagging rebound — wait for HYG/IEF Z hook above -1.5σ / -1.0σ to validate rally`
        : 'Positive credit spread impulse confirming durable risk appetite',
      edgeText: formatEdgeText(hygHealthyEdge, '1Y HYG Z>+0.5σ'),
    },
    {
      action: cotPct >= 75 ? 'BUY' : cotPct <= 22 ? 'SELL' : 'NEUTRAL',
      name: 'COT Commercials Smart Money',
      reading: `${Math.round(cotNet).toLocaleString()} (${fmtOrdinal(cotPct)} 1Y%)`,
      rule: cotPct <= 25
        ? 'Commercial hedgers lean cautious vs leveraged funds — prefer hedged structures'
        : cotPct >= 75
          ? 'Commercials net accumulators — institutional bottom cushion'
          : 'Neutral institutional futures positioning',
      edgeText: formatEdgeText(cotBullEdge, '1Y COT >25k Edge'),
    },
  ];

  // Contrarian View
  let rawContra = 50;
  if (vixPct >= 80 || vix >= 22) rawContra += 18;
  else if (vixPct <= 20) rawContra -= 18;
  if (vixRatio >= 0.98) rawContra += 10;
  if (hygPct <= 10) rawContra += 10; // extreme pessimism, requires credit hook
  if (cotPct >= 75) rawContra += 10;
  else if (cotPct <= 25) rawContra -= 6;
  if (move >= 95) rawContra -= 6; // rate vol tempers immediate bottoming

  const contraScore = Math.max(8, Math.min(94, Math.round(rawContra)));
  const isFearExtreme = vix >= 21 || vixPct >= 78 || vixRatio >= 0.98;
  const isComplacent = vix < 14 && vixPct <= 22 && hygZ > 0.5;

  const contrarian = {
    score: contraScore,
    label: isFearExtreme
      ? 'CONTRARIAN FEAR SPIKE (CONDITIONAL)'
      : isComplacent
        ? 'CONTRARIAN COMPLACENCY ALERT'
        : 'BALANCED VOL / CREDIT SENTIMENT',
    color: isFearExtreme ? '#00E676' : isComplacent ? '#ff3366' : '#38bdf8',
    thesis: isFearExtreme
      ? `Option & credit fear sits at extreme 1Y percentiles (VIX ${fmtOrdinal(vixPct)}, Term ${fmtOrdinal(pct1y.vix_ratio ?? 90)}, HYG ${fmtOrdinal(hygPct)}) while COT commercials sit at ${fmtOrdinal(cotPct)} (${Math.round(cotNet).toLocaleString()}). Historically VIX ≥22 has preceded sharp 20D rebounds once credit stops widening.`
      : isComplacent
        ? `Suppressed vol (${vix.toFixed(2)}, ${fmtOrdinal(vixPct)} 1Y%) and tight credit leave portfolios vulnerable to cheap surprise shocks — buy cheap VIX/SPX put spreads.`
        : `Cross-asset vol & credit pricing is near fair value (YC ${ycBps >= 0 ? `+${ycBps}` : ycBps}bp, VIX ${vix.toFixed(1)}). Wait for >1.5σ dislocation before taking contrarian size.`,
    edgeText: formatEdgeText(vixSpikeEdge, '1Y VIX ≥22 Contrarian Edge'),
    confirmTrigger: `Require HYG/IEF Z uptick from ${hygZ.toFixed(2)}σ + VIX/VIX3M < 0.96x before deploying full risk.`,
    invalidateTrigger: `HYG/IEF Z < -2.5σ accompanied by MOVE > 105 or VIX/VIX3M > 1.05x.`,
    tickers: isFearExtreme
      ? ['SPY', 'QQQ', 'HYG', 'IEF', 'GLD']
      : isComplacent
        ? ['TLT', 'GLD', 'XLP', 'SHY']
        : ['SPY', 'HYG', 'TLT', 'XLF'],
  };

  return { headline, warnings, signals, contrarian };
}

/**
 * ---------------------------------------------------------------------------
 * 3. MACRO LAB INTELLIGENCE BUILDER
 * ---------------------------------------------------------------------------
 */
export function buildMacroLabIntelligence(macroData = {}, curr = {}, allHist = []) {
  const quotes = macroData?.macro_quotes || {};
  const activeRegime = macroData?.active_regime || { id: 'DEFLATION', name: 'Deflation', confidence: 75 };
  const trail = Array.isArray(macroData?.regime_trail) ? macroData.regime_trail : [];
  const crossMatrix = macroData?.cross_asset_matrix || { values: {} };
  const sectorSens = Array.isArray(macroData?.sector_sensitivities) ? macroData.sector_sensitivities : [];

  const getCorr = (a, b) => {
    const v = crossMatrix?.values?.[a]?.[b] ?? crossMatrix?.values?.[b]?.[a];
    return Number.isFinite(Number(v)) ? Number(v) : null;
  };

  const tnxQ = quotes['^TNX'] || {};
  const dxyQ = quotes['DX-Y.NYB'] || {};
  const oilQ = quotes['CL=F'] || {};
  const goldQ = quotes['GC=F'] || {};
  const btcQ = quotes['BTC-USD'] || {};
  const vixQ = quotes['^VIX'] || {};

  const tnxPrice = safeNum(tnxQ.current_price ?? curr.tnx_val, 4.5);
  const dxyPrice = safeNum(dxyQ.current_price, 104);
  const btc20d = safeNum(btcQ.change_20d, 0);
  const oil20d = safeNum(oilQ.change_20d, 0);
  const gold20d = safeNum(goldQ.change_20d, 0);
  const gold1d = safeNum(goldQ.change_1d, 0);
  const vix20d = safeNum(vixQ.change_20d, 0);
  const vix1d = safeNum(vixQ.change_1d, 0);
  const vixPrice = safeNum(vixQ.current_price ?? curr.vix_value, 20);

  // Per-driver stretch & signal pill for the 6 cards
  const driverBadges = {};
  const tagDriver = (sym, q) => {
    const c20 = safeNum(q?.change_20d, 0);
    const c1 = safeNum(q?.change_1d, 0);
    const p = safeNum(q?.current_price, 0);
    if (sym === '^VIX') {
      if (c20 >= 25 && c1 <= -5) return { label: 'VOL CRUSH PIVOT', tone: 'buy' };
      if (c20 >= 25) return { label: 'FEAR SPIKE', tone: 'critical' };
      if (p < 14) return { label: 'COMPLACENT', tone: 'warning' };
      return { label: 'NORMAL VOL', tone: 'neutral' };
    }
    if (sym === '^TNX') {
      if (p >= 4.75) return { label: 'NEAR 5% CAP', tone: 'warning' };
      if (c20 <= -5) return { label: 'YIELD EASING', tone: 'buy' };
      if (c20 >= 5) return { label: 'RATE SURGE', tone: 'critical' };
      return { label: 'RANGEBOUND', tone: 'neutral' };
    }
    if (sym === 'DX-Y.NYB') {
      if (p >= 106 || c20 >= 4) return { label: 'USD SQUEEZE', tone: 'warning' };
      if (c20 <= -3) return { label: 'USD EASING', tone: 'buy' };
      return { label: 'NEUTRAL USD', tone: 'neutral' };
    }
    if (c20 <= -12) return { label: 'DEEP OVERSOLD', tone: c1 > 1.5 ? 'buy' : 'warning' };
    if (c20 <= -6) return { label: c1 > 1.5 ? 'BOUNCE TRY' : 'SOFT 20D', tone: c1 > 1.5 ? 'buy' : 'neutral' };
    if (c20 >= 12) return { label: 'OVERBOUGHT', tone: 'warning' };
    return { label: 'TREND BALANCED', tone: 'neutral' };
  };
  Object.entries(quotes).forEach(([sym, q]) => {
    driverBadges[sym] = tagDriver(sym, q);
  });

  // Trail velocity (last 4 weekly points)
  const lastPt = trail.length ? trail[trail.length - 1] : { growth_score: -1, inflation_score: -1 };
  const prevTrailPt = trail.length > 3 ? trail[trail.length - 4] : (trail[0] || lastPt);
  const gVal = safeNum(lastPt.growth_score, 0);
  const iVal = safeNum(lastPt.inflation_score, 0);
  const dg4w = gVal - safeNum(prevTrailPt.growth_score, gVal);
  const di4w = iVal - safeNum(prevTrailPt.inflation_score, iVal);

  const nextBoundary = Math.abs(gVal) < Math.abs(iVal)
    ? (gVal < 0 ? 'Q4 GOLDILOCKS (if Growth > 0)' : 'Q3 DEFLATION (if Growth < 0)')
    : (iVal < 0 ? 'Q2 STAGFLATION (if Yields/Oil > 0)' : 'Q3 DEFLATION (if Inflation < 0)');

  const spyTnxCorr = getCorr('SPY', '^TNX');
  const spyVixCorr = getCorr('SPY', '^VIX');
  const spyBtcCorr = getCorr('SPY', 'BTC-USD');

  const regimeColors = {
    REFLATION: '#fbbf24',
    STAGFLATION: '#ff3366',
    DEFLATION: '#00F0FF',
    GOLDILOCKS: '#00E676',
  };

  const headline = {
    badge: `ACTIVE ${activeRegime.id || 'DEFLATION'} (${activeRegime.confidence || 75}% CONF)`,
    color: regimeColors[activeRegime.id] || '#00F0FF',
    summary: `Growth ${gVal >= 0 ? `+${gVal.toFixed(1)}` : gVal.toFixed(1)} (${dg4w >= 0 ? 'improving' : 'cooling'} 4W ${fmtVal(dg4w, 1)}) · Inflation ${iVal >= 0 ? `+${iVal.toFixed(1)}` : iVal.toFixed(1)} (${di4w >= 0 ? 'rising' : 'easing'} 4W ${fmtVal(di4w, 1)}). Closest flip: ${nextBoundary}.`,
  };

  // Warnings
  const warnings = [];
  if (tnxPrice >= 4.75) {
    warnings.push({
      severity: tnxPrice >= 5.0 ? 'CRITICAL' : 'WARNING',
      title: '10Y Yield Near Valuation Ceiling',
      metric: `10Y ${tnxPrice.toFixed(2)}% (SPY ρ ${spyTnxCorr != null ? `${spyTnxCorr >= 0 ? '+' : ''}${spyTnxCorr.toFixed(2)}` : '—'})`,
      detail: 'Sustained moves above 4.85–5.00% compress long-duration tech & housing multiples; positive SPY↔TNX corr shows bonds offering limited cushion unless growth weakens further.',
    });
  }
  if (btc20d <= -12) {
    warnings.push({
      severity: btc20d <= -20 ? 'CRITICAL' : 'WARNING',
      title: 'Global Liquidity Contraction (BTC)',
      metric: `BTC ${fmtPct(btc20d, 1)} 20D (SPY ρ ${spyBtcCorr != null ? `+${spyBtcCorr.toFixed(2)}` : '—'})`,
      detail: 'Sharp 20D crypto drawdown signals tightening M2/risk-budget liquidity that typically weighs on high-beta equity risk.',
    });
  }
  if (spyVixCorr != null && spyVixCorr <= -0.78) {
    warnings.push({
      severity: 'WARNING',
      title: 'High Macro-Beta Correlation Lock',
      metric: `SPY ↔ VIX 90D ρ = ${spyVixCorr.toFixed(2)}`,
      detail: 'Extreme inverse index-to-vol coupling means macro vol spikes dominate single-stock fundamentals; keep gross exposure hedged.',
    });
  }
  if (oil20d <= -12 || dxyPrice >= 105.5) {
    warnings.push({
      severity: 'WARNING',
      title: oil20d <= -12 ? 'Disinflationary Energy Flush' : 'Global Dollar Liquidity Squeeze',
      metric: `WTI ${fmtPct(oil20d, 1)} 20D · DXY ${dxyPrice.toFixed(2)}`,
      detail: 'Steep commodity demand drop and resilient USD reinforce Q3 Deflationary growth-scare pricing.',
    });
  }
  if (warnings.length === 0) {
    warnings.push({
      severity: 'CLEAR',
      title: 'Macro Cross-Asset Volatility Balanced',
      metric: `10Y ${tnxPrice.toFixed(2)}% · DXY ${dxyPrice.toFixed(1)} · VIX ${vixPrice.toFixed(1)}`,
      detail: 'No acute rate-ceiling, dollar squeeze, or liquidity shock detected across the 6 macro drivers.',
    });
  }

  // Buy / Sell / Rotation Signals from live sector sensitivities + regime + 10Y edge
  const byTnxAsc = [...sectorSens].sort((a, b) => safeNum(a.corr_tnx) - safeNum(b.corr_tnx));
  const byVixSafe = [...sectorSens].sort((a, b) => safeNum(b.corr_gold) - safeNum(a.corr_gold));
  const favoredTop = (activeRegime.favored_sectors || byTnxAsc.slice(0, 3).map((s) => s.symbol)).slice(0, 4);
  const avoidTop = (activeRegime.unfavored_sectors || byVixSafe.slice(-3).map((s) => s.symbol)).slice(0, 4);

  const spyVixEdge = computeHistoricalEdge(allHist, (b) => safeNum(b.vix) >= 22, { minGap: 3 });
  const tnxEasingEdge = computeHistoricalEdge(
    allHist,
    (b, idx, arr) => idx >= 5 && safeNum(b.tnx) < safeNum(arr[idx - 5]?.tnx) - 0.12,
    { minGap: 4 },
  );

  const signals = [
    {
      action: 'BUY',
      name: `${activeRegime.id || 'REGIME'} Overweight Rotation`,
      reading: favoredTop.join(' · '),
      rule: `10Y easing (${fmtPct(tnxQ.change_5d, 1)} 5D) & oil ${fmtPct(oil20d, 1)} 20D favor duration, defensives & gold`,
      edgeText: formatEdgeText(tnxEasingEdge, '1Y SPY on 10Y -12bp flight (favors bonds/def)'),
    },
    {
      action: 'SELL',
      name: 'Regime Headwind / Underweight',
      reading: avoidTop.join(' · '),
      rule: 'Trim high-beta cyclicals or energy drag while Growth score remains negative',
      edgeText: `Growth ${gVal.toFixed(1)} vs Deflation threshold 0.0`,
    },
    {
      action: vix20d >= 25 && vix1d <= -5 ? 'BUY' : vixPrice >= 26 ? 'WATCH' : 'NEUTRAL',
      name: 'Macro Vol-Crush Transition Trigger',
      reading: `VIX ${vixPrice.toFixed(1)} (${fmtPct(vix1d, 1)} 1D / ${fmtPct(vix20d, 1)} 20D)`,
      rule: gVal < 0
        ? `Quadrant flips to Q4 GOLDILOCKS once Growth crosses > 0.0 & VIX breaks < 20`
        : 'Goldilocks / Reflation growth expansion active — press QQQ/SMH leadership',
      edgeText: formatEdgeText(spyVixEdge, '1Y VIX ≥22 Edge'),
    },
  ];

  // Contrarian Crowded Stretch Radar
  const stretched = [
    { label: 'VIX', chg20: vix20d, chg1: vix1d, dir: vix20d >= 20 ? 'CROWDED FEAR' : vix20d <= -20 ? 'CROWDED CALM' : 'NORMAL', ticker: 'SPY' },
    { label: 'BTC', chg20: btc20d, chg1: safeNum(btcQ.change_1d, 0), dir: btc20d <= -12 ? 'OVERSOLD' : btc20d >= 15 ? 'OVERBOUGHT' : 'NORMAL', ticker: 'IBIT' },
    { label: 'WTI Oil', chg20: oil20d, chg1: safeNum(oilQ.change_1d, 0), dir: oil20d <= -10 ? 'OVERSOLD' : oil20d >= 12 ? 'OVERBOUGHT' : 'NORMAL', ticker: 'XLE' },
    { label: 'Gold', chg20: gold20d, chg1: gold1d, dir: gold20d <= -7 ? 'PULLBACK BOUNCE' : gold20d >= 10 ? 'CROWDED LONG' : 'NORMAL', ticker: 'GLD' },
  ].sort((a, b) => Math.abs(b.chg20) - Math.abs(a.chg20));

  const extremeCount = stretched.filter((s) => s.dir !== 'NORMAL').length;
  const macroContraScore = Math.min(
    92,
    Math.max(12, Math.round(50 + (vix20d >= 20 ? 18 : vix20d <= -20 ? -16 : 0) + (btc20d <= -15 ? 10 : 0) + (oil20d <= -12 ? 8 : 0))),
  );

  const topStretch = stretched[0];
  const secondStretch = stretched[1];

  const contrarian = {
    score: macroContraScore,
    label: macroContraScore >= 65
      ? 'CONTRARIAN MACRO STRETCH'
      : macroContraScore <= 35
        ? 'CONTRARIAN MACRO EUPHORIA'
        : 'BALANCED MACRO DISPERSION',
    color: macroContraScore >= 65 ? '#00E676' : macroContraScore <= 35 ? '#ff3366' : '#fbbf24',
    thesis: `${extremeCount} macro drivers are >1.5σ stretched on 20D lookback led by ${topStretch.label} (${fmtPct(topStretch.chg20, 1)} 20D · ${topStretch.dir}) and ${secondStretch.label} (${fmtPct(secondStretch.chg20, 1)} 20D · ${secondStretch.dir}). Historically sharp simultaneous VIX spikes + commodity/crypto washouts revert violently once yields cool.`,
    edgeText: formatEdgeText(spyVixEdge, '1Y Fear-Stretch Edge'),
    confirmTrigger: `Add contrarian growth/energy only when Growth score ticks above ${(gVal + 0.5).toFixed(1)} & DXY stalls < 105.`,
    invalidateTrigger: '10Y breaks > 5.05% alongside USD > 106 (stagflation tightening shock).',
    tickers: ['QQQ', 'SMH', 'XLE', 'GLD', 'TLT', 'XLU'],
    stretchedList: stretched,
  };

  return { headline, driverBadges, warnings, signals, contrarian };
}

const clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, v));

/**
 * Compute transparent multi-factor Fear & Greed composite (0 = Extreme Fear, 100 = Extreme Greed)
 * identically from either `current_health` OR any `historical_data` daily bar.
 * Incorporates 6 internal breadth/vol/credit factors + Live CFTC COT positioning + Live NAAIM Exposure (when fresh).
 */
export function scoreFearGreedBar(bar = {}, ctx = {}) {
  const vix = safeNum(bar?.vix_value ?? bar?.vix, 18);
  const vixRatio = safeNum(bar?.vix_ratio, 0.95);
  const p50 = safeNum(bar?.pct_above_50_value ?? bar?.pct_above_50, 50);
  const p200 = safeNum(bar?.pct_above_200_value ?? bar?.pct_above_200, 50);
  const hygZ = safeNum(bar?.hyg_zscore_val ?? bar?.hyg_zscore, 0);
  const nhnl10 = safeNum(bar?.nhnl_10d_ma ?? bar?.nhnl_10, 0);

  const vixScore = clamp(100 - ((vix - 12) / 22) * 100, 0, 100);
  const termScore = clamp(100 - ((vixRatio - 0.80) / 0.32) * 100, 0, 100);
  const p50Score = clamp(((p50 - 15) / 70) * 100, 0, 100);
  const p200Score = clamp(((p200 - 20) / 65) * 100, 0, 100);
  const creditScore = clamp(((hygZ + 2.5) / 5.0) * 100, 0, 100);
  const nhnlScore = clamp(((nhnl10 + 2500) / 5000) * 100, 0, 100);

  const components = [
    { id: 'vix', label: 'VIX', raw: vix.toFixed(1), score: Math.round(vixScore) },
    { id: 'term', label: 'VIX/3M', raw: `${vixRatio.toFixed(2)}x`, score: Math.round(termScore) },
    { id: 'p50', label: '>50d', raw: `${p50.toFixed(0)}%`, score: Math.round(p50Score) },
    { id: 'p200', label: '>200d', raw: `${p200.toFixed(0)}%`, score: Math.round(p200Score) },
    { id: 'credit', label: 'Credit', raw: `${hygZ >= 0 ? '+' : ''}${hygZ.toFixed(2)}σ`, score: Math.round(creditScore) },
    { id: 'nhnl', label: 'NH-NL', raw: `${nhnl10 >= 0 ? '+' : ''}${Math.round(nhnl10)}`, score: Math.round(nhnlScore) },
  ];
  const pillarScores = [vixScore, termScore, p50Score, p200Score, creditScore, nhnlScore];

  // Pillar 7: Live CFTC COT Institutional Positioning (TFF Asset Mgr % OI or Legacy Commercials Net fallback)
  const pos = bar?.positioning || null;
  const amPct1y = pos?.cot_asset_mgr_pct_1y;
  const amPctOi = pos?.cot_asset_mgr_pct_oi ?? bar?.cot_am_pct;
  const hasAmSeries = Number.isFinite(Number(amPctOi)) && Number.isFinite(ctx.amMin) && Number.isFinite(ctx.amMax) && ctx.amMax > ctx.amMin;
  if (amPct1y != null && Number.isFinite(Number(amPct1y))) {
    const cotScore = clamp(Number(amPct1y), 0, 100);
    const oiTxt = amPctOi != null ? `${Number(amPctOi).toFixed(1)}%` : `${Math.round(cotScore)}%ile`;
    pillarScores.push(cotScore);
    components.push({
      id: 'cot',
      label: 'COT AM',
      raw: `${oiTxt} (${Math.round(cotScore)}%)`,
      shortRaw: `${oiTxt}`,
      score: Math.round(cotScore),
    });
  } else if (hasAmSeries) {
    const amVal = Number(amPctOi);
    const cotScore = clamp(((amVal - ctx.amMin) / (ctx.amMax - ctx.amMin)) * 100, 0, 100);
    pillarScores.push(cotScore);
    components.push({
      id: 'cot',
      label: 'COT AM',
      raw: `${amVal.toFixed(1)}%`,
      shortRaw: `${amVal.toFixed(1)}%`,
      score: Math.round(cotScore),
    });
  } else {
    const rawCotComm = bar?.cot_net_val ?? bar?.cot_net;
    if (rawCotComm != null && Number.isFinite(Number(rawCotComm))) {
      // Commercials hedge short into crowd optimism & buy bottoms; invert so crowd greed = high score
      const commScore = clamp(50 - (Number(rawCotComm) / 150000) * 50, 0, 100);
      pillarScores.push(commScore);
      components.push({
        id: 'cot',
        label: 'COT Comm',
        raw: `${Math.round(Number(rawCotComm) / 1000)}k`,
        shortRaw: `${Math.round(Number(rawCotComm) / 1000)}k`,
        score: Math.round(commScore),
      });
    }
  }

  // Pillar 8: NAAIM Exposure Index (ONLY weighted when fresh — never uses 3-month delayed data)
  const rawNaaim = pos
    ? (pos.naaim_live_active && pos.naaim_val != null ? Number(pos.naaim_val) : NaN)
    : (bar?.naaim_exposure != null ? Number(bar.naaim_exposure) : NaN);
  if (Number.isFinite(rawNaaim)) {
    const naaimScore = clamp(((rawNaaim - 20) / 85) * 100, 0, 100);
    pillarScores.push(naaimScore);
    components.push({
      id: 'naaim',
      label: 'NAAIM',
      raw: `${rawNaaim.toFixed(1)}`,
      shortRaw: `${rawNaaim.toFixed(1)}`,
      score: Math.round(naaimScore),
    });
  }

  const score = Number(
    (pillarScores.reduce((s, x) => s + x, 0) / pillarScores.length).toFixed(1),
  );

  return {
    score,
    activeCount: pillarScores.length,
    components,
  };
}

/**
 * Synthesizes 3 institutional semi-circular gauges from live Market Health,
 * 50Y Cycle Verdict, and 10Y Multi-Sector Money Flow data:
 *   1. Current Market Health (0-100)
 *   2. Fear & Greed Index (0-100)
 *   3. Top / Bottom Cycle Proximity Dial (-100 Bottom <-> +100 Top)
 */
export function buildMarketHealthGauges(curr = {}, allHist = [], cycleVerdict = null, sectorFlowSnap = null) {
  const safeCurr = curr || {};
  const histArr = Array.isArray(allHist) ? allHist : [];

  // -------------------------------------------------------------------------
  // 1. CURRENT MARKET HEALTH GAUGE (0..100)
  // -------------------------------------------------------------------------
  const lastHistBar = histArr.length ? histArr[histArr.length - 1] : null;
  const fallbackHealth = lastHistBar ? safeNum(lastHistBar.health_oscillator, 50) : 50;
  const healthScore = clamp(
    Number(safeNum(safeCurr.score_value, fallbackHealth).toFixed(1)),
    0,
    100,
  );
  const hist5dBar = histArr.length >= 6 ? histArr[histArr.length - 6] : null;
  const fallbackHealthDelta = hist5dBar
    ? healthScore - safeNum(hist5dBar.health_oscillator, healthScore)
    : 0;
  const healthDelta5d = Number(safeNum(safeCurr.score_5d_delta, fallbackHealthDelta).toFixed(1));
  const histHealthScores = histArr
    .map((b) => safeNum(b?.health_oscillator, NaN))
    .filter((v) => Number.isFinite(v));
  const computedHealthPct1y = histHealthScores.length >= 10
    ? Math.round((histHealthScores.filter((s) => s <= healthScore).length / histHealthScores.length) * 100)
    : null;
  const healthPct1y = safeCurr.percentiles_1y?.score_value != null
    ? Math.round(safeNum(safeCurr.percentiles_1y.score_value))
    : computedHealthPct1y;

  let healthZone = { label: 'CAUTIOUS CHOP', color: '#fbbf24' };
  if (healthScore < 20) healthZone = { label: 'EXTREME WASHOUT', color: '#ff3366' };
  else if (healthScore < 40) healthZone = { label: 'RISK-OFF DEFENSE', color: '#fb7185' };
  else if (healthScore >= 80) healthZone = { label: 'EUPHORIA RISK', color: '#00E676' };
  else if (healthScore >= 60) healthZone = { label: 'RISK-ON BULL', color: '#34d399' };

  const healthBucketPred = healthScore < 40
    ? (b) => safeNum(b?.health_oscillator, 50) < 40
    : healthScore >= 60
      ? (b) => safeNum(b?.health_oscillator, 50) >= 60
      : (b) => {
          const v = safeNum(b?.health_oscillator, 50);
          return v >= 40 && v < 60;
        };
  const healthBucketTag = healthScore < 40 ? '<40 Risk-Off' : healthScore >= 60 ? '≥60 Risk-On' : '40–60 Chop';
  const healthEdge = computeHistoricalEdge(histArr, healthBucketPred, { minGap: 3 });

  const p50Val = safeNum(safeCurr.pct_above_50_value ?? lastHistBar?.pct_above_50, 50);
  const p200Val = safeNum(safeCurr.pct_above_200_value ?? lastHistBar?.pct_above_200, 50);
  const mcoVal = safeNum(safeCurr.mco_value ?? lastHistBar?.mco, 0);
  const vixVal = safeNum(safeCurr.vix_value ?? lastHistBar?.vix, 18);
  const hygZ = safeNum(safeCurr.hyg_zscore_val ?? lastHistBar?.hyg_zscore, 0);

  const healthGauge = {
    score: healthScore,
    delta5d: healthDelta5d,
    percentile1y: healthPct1y,
    zoneLabel: healthZone.label,
    color: healthZone.color,
    factors: [
      { label: '>50d', val: `${p50Val.toFixed(0)}%`, tone: p50Val >= 50 ? 'bull' : 'bear' },
      { label: 'MCO', val: `${mcoVal >= 0 ? '+' : ''}${Math.round(mcoVal)}`, tone: mcoVal >= 0 ? 'bull' : 'bear' },
      { label: 'HYG Z', val: `${hygZ >= 0 ? '+' : ''}${hygZ.toFixed(2)}σ`, tone: hygZ >= 0 ? 'bull' : 'bear' },
    ],
    edgeText: formatEdgeText(healthEdge, `1Y SPY (${healthBucketTag})`),
  };

  // -------------------------------------------------------------------------
  // 2. FEAR & GREED INDEX GAUGE (0..100) — Breadth/Vol/Credit + COT + NAAIM
  // -------------------------------------------------------------------------
  const amHistVals = histArr
    .map((b) => Number(b?.cot_am_pct))
    .filter((v) => Number.isFinite(v));
  const fgCtx = {
    amMin: amHistVals.length ? Math.min(...amHistVals) : 34,
    amMax: amHistVals.length ? Math.max(...amHistVals) : 52,
  };
  const fgNow = scoreFearGreedBar(Object.keys(safeCurr).length ? safeCurr : (lastHistBar || {}), fgCtx);
  const histFgSeries = histArr.map((b) => scoreFearGreedBar(b, fgCtx).score);
  const fg5dAgo = histFgSeries.length >= 6 ? histFgSeries[histFgSeries.length - 6] : fgNow.score;
  const fgDelta5d = Number((fgNow.score - fg5dAgo).toFixed(1));
  const fgPct1y = histFgSeries.length >= 10
    ? Math.round((histFgSeries.filter((s) => s <= fgNow.score).length / histFgSeries.length) * 100)
    : null;

  let fgZone = { label: 'NEUTRAL SENTIMENT', color: '#fbbf24' };
  if (fgNow.score < 20) fgZone = { label: 'EXTREME FEAR', color: '#ff3366' };
  else if (fgNow.score < 40) fgZone = { label: 'FEAR / HEDGED', color: '#f97316' };
  else if (fgNow.score >= 80) fgZone = { label: 'EXTREME GREED', color: '#00E676' };
  else if (fgNow.score >= 60) fgZone = { label: 'GREED / EXPANSION', color: '#34d399' };

  const fgBucketPred = fgNow.score <= 30
    ? (_b, idx) => histFgSeries[idx] <= 30
    : fgNow.score <= 45
      ? (_b, idx) => histFgSeries[idx] > 30 && histFgSeries[idx] <= 45
      : fgNow.score <= 60
        ? (_b, idx) => histFgSeries[idx] > 45 && histFgSeries[idx] <= 60
        : (_b, idx) => histFgSeries[idx] > 60;
  const fgBucketTag = fgNow.score <= 30
    ? '≤30 Deep Fear'
    : fgNow.score <= 45
      ? '30–45 Fear'
      : fgNow.score <= 60
        ? '45–60 Neutral'
        : '>60 Greed';
  const fgEdge = computeHistoricalEdge(histArr, fgBucketPred, { minGap: 3 });

  const cMap = {};
  fgNow.components.forEach((c) => { cMap[c.id] = c; });
  const toneFromSub = (sub) => (sub >= 60 ? 'bull' : sub <= 40 ? 'bear' : 'neutral');

  const posData = safeCurr.positioning || {};
  const naaimInfo = {
    val: posData.naaim_val != null ? Number(posData.naaim_val) : null,
    date: posData.naaim_date || null,
    ageDays: posData.naaim_age_days != null ? Number(posData.naaim_age_days) : null,
    wowDelta: posData.naaim_wow_delta != null ? Number(posData.naaim_wow_delta) : null,
    isDelayed: posData.naaim_is_delayed !== false,
    liveActive: posData.naaim_live_active === true,
    source: posData.naaim_source || 'PUBLIC_NAAIM',
  };

  const fgFactors = [
    { label: 'VIX', val: cMap.vix?.raw || `${vixVal.toFixed(1)}`, tone: toneFromSub(cMap.vix?.score ?? 50) },
    { label: '>50d', val: cMap.p50?.raw || `${p50Val.toFixed(0)}%`, tone: toneFromSub(cMap.p50?.score ?? 50) },
    { label: 'Credit', val: cMap.credit?.raw || `${hygZ.toFixed(2)}σ`, tone: toneFromSub(cMap.credit?.score ?? 50) },
    ...(cMap.cot
      ? [{ label: cMap.cot.label, val: cMap.cot.shortRaw || cMap.cot.raw, tone: toneFromSub(cMap.cot.score) }]
      : [{ label: 'NH-NL', val: cMap.nhnl?.raw || '0', tone: toneFromSub(cMap.nhnl?.score ?? 50) }]),
  ];

  const fearGreedGauge = {
    score: fgNow.score,
    delta5d: fgDelta5d,
    percentile1y: fgPct1y,
    activeCount: fgNow.activeCount,
    zoneLabel: fgZone.label,
    color: fgZone.color,
    components: fgNow.components,
    factors: fgFactors,
    naaim: naaimInfo,
    cotAsOf: posData.cot_as_of || null,
    edgeText: formatEdgeText(fgEdge, `1Y SPY (${fgBucketTag})`),
  };

  // -------------------------------------------------------------------------
  // 3. TOP / BOTTOM CYCLE PROXIMITY DIAL (-100 Bottom <-> +100 Top)
  // -------------------------------------------------------------------------
  const weightedAvg = (items) => {
    const valid = items.filter((it) => it && Number.isFinite(it.val) && it.w > 0);
    if (!valid.length) return 0;
    const wSum = valid.reduce((s, it) => s + it.w, 0);
    return valid.reduce((s, it) => s + (it.val * it.w), 0) / wSum;
  };

  const zbtMin = safeNum(safeCurr.zbt_10d_min, 50);
  const healthBot = clamp(
    (p50Val < 35 ? 35 : p50Val < 45 ? 18 : 0)
    + (p200Val < 35 ? 25 : 0)
    + (zbtMin < 40 ? 20 : 0)
    + ((mcoVal > 250 && p50Val < 45) || mcoVal < -300 ? 20 : 0),
    0,
    100,
  );
  const healthTop = clamp(
    (p50Val >= 75 ? 30 : p50Val >= 65 ? 15 : 0)
    + (vixVal < 14 ? 25 : vixVal < 16 ? 10 : 0)
    + (safeCurr.hindenburg_active ? 25 : 0)
    + (safeCurr.titanic_active ? 20 : 0)
    + (hygZ < -0.75 && p50Val > 60 ? 20 : 0),
    0,
    100,
  );

  let cycleBot = null;
  let cycleTop = null;
  if (cycleVerdict) {
    const phase = cycleVerdict.phase_code;
    cycleBot = phase === 'CONFIRMED_BOTTOM'
      ? 88
      : phase === 'APPROACHING_BOTTOM'
        ? Math.max(72, safeNum(cycleVerdict.bottom_score, 72))
        : clamp(safeNum(cycleVerdict.bottom_score, 0), 0, 100);
    cycleTop = phase === 'CONFIRMED_TOP'
      ? 90
      : phase === 'APPROACHING_TOP'
        ? Math.max(72, safeNum(cycleVerdict.top_score, 72))
        : clamp(safeNum(cycleVerdict.top_score, 0), 0, 100);
  }

  const flowBot = sectorFlowSnap?.bottom_capitulation_score != null
    ? clamp(safeNum(sectorFlowSnap.bottom_capitulation_score, 0), 0, 100)
    : null;
  const flowTop = sectorFlowSnap?.top_risk_score != null
    ? clamp(safeNum(sectorFlowSnap.top_risk_score, 0), 0, 100)
    : null;

  // Institutional Positioning Engine (CFTC COT Asset Mgr/Comm/Lev Funds + Live NAAIM when fresh)
  const amPct1y = posData.cot_asset_mgr_pct_1y ?? safeCurr.percentiles_1y?.cot_am_pct ?? null;
  const commPct1y = posData.cot_comm_pct_1y ?? safeCurr.percentiles_1y?.cot_net ?? null;
  const levPct1y = posData.cot_lev_funds_pct_1y ?? safeCurr.percentiles_1y?.cot_lev_pct ?? null;
  const hasCotPos = amPct1y != null || commPct1y != null || levPct1y != null;
  const hasLiveNaaim = naaimInfo.liveActive && naaimInfo.val != null && Number.isFinite(naaimInfo.val);

  let posBot = null;
  let posTop = null;
  if (hasCotPos || hasLiveNaaim) {
    const amNum = amPct1y != null ? safeNum(amPct1y, 50) : 50;
    const commNum = commPct1y != null ? safeNum(commPct1y, 50) : 50;
    const levNum = levPct1y != null ? safeNum(levPct1y, 50) : 50;
    const nVal = hasLiveNaaim ? naaimInfo.val : null;

    posBot = clamp(
      (amPct1y != null ? (amNum <= 15 ? 45 : amNum <= 30 ? 25 : 0) : 0)
      + (commPct1y != null ? (commNum >= 80 ? 35 : commNum >= 65 ? 15 : 0) : 0)
      + (levPct1y != null ? (levNum <= 20 ? 20 : 0) : 0)
      + (nVal != null ? (nVal <= 35 ? 50 : nVal <= 55 ? 25 : 0) : 0),
      0,
      100,
    );
    posTop = clamp(
      (amPct1y != null ? (amNum >= 85 ? 40 : amNum >= 70 ? 20 : 0) : 0)
      + (commPct1y != null ? (commNum <= 20 ? 35 : commNum <= 35 ? 15 : 0) : 0)
      + (levPct1y != null ? (levNum >= 85 ? 25 : 0) : 0)
      + (nVal != null ? (nVal >= 95 ? 50 : nVal >= 85 ? 25 : 0) : 0),
      0,
      100,
    );
  }

  const bottomProximity = Math.round(weightedAvg([
    { val: cycleBot, w: 0.40 },
    { val: flowBot, w: 0.25 },
    { val: healthBot, w: 0.20 },
    { val: posBot, w: 0.15 },
  ]));
  const topProximity = Math.round(weightedAvg([
    { val: cycleTop, w: 0.40 },
    { val: flowTop, w: 0.25 },
    { val: healthTop, w: 0.20 },
    { val: posTop, w: 0.15 },
  ]));

  const netIndex = clamp(Math.round(topProximity - bottomProximity), -100, 100);
  const dialValue = clamp(Number((50 + (netIndex / 2)).toFixed(1)), 0, 100);

  let proxZone = { label: 'MID-CYCLE EQUILIBRIUM', color: '#38bdf8', action: 'Balance core exposure; follow RS sector leaders and MCO trend.' };
  if (dialValue <= 22) {
    proxZone = {
      label: cycleVerdict?.phase_code === 'CONFIRMED_BOTTOM' ? 'CONFIRMED BOTTOM PIVOT' : 'APPROACHING BOTTOM',
      color: '#00E676',
      action: 'Capitulation bottom cluster active: scale staged longs into RS leaders.',
    };
  } else if (dialValue <= 40) {
    proxZone = {
      label: 'EARLY BOTTOM RECOVERY',
      color: '#34d399',
      action: 'Post-washout healing phase: accumulate strongest high-RS breakouts on dips.',
    };
  } else if (dialValue >= 78) {
    proxZone = {
      label: cycleVerdict?.phase_code === 'CONFIRMED_TOP' ? 'CONFIRMED TOP RISK' : 'APPROACHING TOP / RISK',
      color: '#ff3366',
      action: 'Late-cycle euphoria & distribution signals: tighten trailing stops and hedge.',
    };
  } else if (dialValue >= 60) {
    proxZone = {
      label: 'LATE-CYCLE / TOP WATCH',
      color: '#fbbf24',
      action: 'Elevated top-risk clustering: trim overextended beta and avoid chasing.',
    };
  }

  const cycleAction = (cycleVerdict?.action_summary && (
    (netIndex < 0 && String(cycleVerdict.phase_code || '').includes('BOTTOM'))
    || (netIndex > 0 && String(cycleVerdict.phase_code || '').includes('TOP'))
  ))
    ? cycleVerdict.action_summary
    : proxZone.action;

  const engines = [
    cycleVerdict
      ? {
          label: '50Y',
          val: cycleVerdict.phase_code === 'CONFIRMED_BOTTOM'
            ? 'CONF BOT'
            : cycleVerdict.phase_code === 'APPROACHING_BOTTOM'
              ? `BOT ${Math.round(cycleBot)}`
              : cycleVerdict.phase_code === 'CONFIRMED_TOP'
                ? 'CONF TOP'
                : cycleVerdict.phase_code === 'APPROACHING_TOP'
                  ? `TOP ${Math.round(cycleTop)}`
                  : `B${Math.round(safeNum(cycleVerdict.bottom_score, 0))}/T${Math.round(safeNum(cycleVerdict.top_score, 0))}`,
          tone: netIndex <= -20 ? 'bull' : netIndex >= 20 ? 'bear' : 'neutral',
        }
      : null,
    sectorFlowSnap
      ? {
          label: '10Y Flow',
          val: `B${Math.round(flowBot)} / T${Math.round(flowTop)}`,
          tone: flowBot > flowTop + 15 ? 'bull' : flowTop > flowBot + 15 ? 'bear' : 'neutral',
        }
      : null,
    {
      label: 'Breadth',
      val: `B${Math.round(healthBot)} / T${Math.round(healthTop)}`,
      tone: healthBot > healthTop + 15 ? 'bull' : healthTop > healthBot + 15 ? 'bear' : 'neutral',
    },
    (posBot != null && posTop != null)
      ? {
          label: hasLiveNaaim ? 'COT+NAAIM' : 'COT',
          val: `B${Math.round(posBot)} / T${Math.round(posTop)}`,
          tone: posBot > posTop + 15 ? 'bull' : posTop > posBot + 15 ? 'bear' : 'neutral',
        }
      : null,
  ].filter(Boolean);

  const cycleProximity = {
    dialValue,
    netIndex,
    bottomProximity,
    topProximity,
    zoneLabel: proxZone.label,
    color: proxZone.color,
    actionSummary: cycleAction,
    engines,
  };

  return {
    health: healthGauge,
    fearGreed: fearGreedGauge,
    cycleProximity,
  };
}

