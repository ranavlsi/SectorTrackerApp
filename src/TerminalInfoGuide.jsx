import React, { useState } from 'react';
import { Info, X } from 'lucide-react';

export const FOOTPRINT_GUIDE_TABS = [
  {
    id: 'concepts',
    label: '1. On-Chart Marks & Flow Concepts',
    cards: [
      {
        heading: 'Adaptive ATR Bins & Diagonal Imbalances',
        summary: 'Footprint bins scale dynamically to each stock’s ATR20 and price tier ($13 SOFI vs $350 TSLA) so clusters stay readable.',
        bullets: [
          'Cell format: Bid (passive hits) × Ask (aggressive buys). Diagonal compare checks Ask[p] vs Bid[p - 1 tick] >= 3x.',
          '🟢 IMB+ / Projected Green Zone: 3+ stacked Ask imbalances = aggressive institutional buying support projected rightward.',
          '🔴 IMB− / Projected Red Zone: 3+ stacked Bid imbalances = aggressive supply wall projected rightward.',
        ],
      },
      {
        heading: 'Traps, Absorption & Delta Divergences',
        summary: 'Exposes where market orders got trapped or absorbed by resting limit liquidity at extremes.',
        bullets: [
          '🪤 TRAP↑ / 🚨 TRAP↓: Heavy volume/POC pushed near an extreme wick followed by an immediate close away from trapped traders.',
          '🛡️ ABS↑ / 🧱 ABS↓: High volume with net negative delta yet bar closes strongly UP (or vice-versa) = limit wall absorption.',
          '⚡ DIV↑ / ⚠️ DIV↓: Price makes a new high/low while Cumulative Volume Delta (CVD) diverges and fails to confirm.',
          '⚠ UNF H / UNF L: Unfinished Auctions (>18% minor side) — filtered strictly to Swing Highs/Lows, Session Extremes, Call/Put Walls, VWAP & VA Support/Resistance (mid-candle noise suppressed).',
        ],
      },
      {
        heading: 'Price Rail Confluence & Crosshair Bar',
        summary: 'Combines intraday order flow directly with Market Profile and Options Gamma levels on the price axis.',
        bullets: [
          'VPOC / VW: Session Volume POC & VWAP. 21H / 21P / 21L: 21-Day Value Area High, POC, Low.',
          'CW / PW / MP: Live Options Call Wall, Put Wall & Max Pain pinned directly onto the matching Footprint price rows.',
          'Use "🏷️ On-Chart Marks ON/OFF" or hover any Bid×Ask cell to inspect bar volume %, delta & exact confluence.',
        ],
      },
    ],
  },
  {
    id: 'playbooks',
    label: '2. Order-Flow Playbooks & Confluence',
    cards: [
      {
        heading: 'A+ AMT × Order Flow × GEX Grading',
        summary: 'Filter by "🔥 A+ AMT+OF Confluence" to isolate setups where Order Flow, Value Area Migration & GEX agree.',
        bullets: [
          'A+ Setup: Positive/rising CVD + Stacked Buy Imbalances + Higher 21D VA + Put Wall defense below.',
          'CONFLICT Warning: High bullish OF score occurring against a Lower VA or directly underneath a major Call Wall.',
          '1-Click Handoff: Click "📊 Profile" from any card or workbench modal to audit the full 30m TPO & Composite VP structure.',
        ],
      },
      {
        heading: 'Core Execution Triggers',
        summary: 'Best intraday entries wait for an active imbalance zone or trapped reversal at an AMT structural level.',
        bullets: [
          'Stacked Buy Retest: Enter pullback into an active 🟢 IMB+ zone when Bid volume dries up near Session VWAP / 21D VPOC.',
          'Trapped Sellers Reclaim: Long when sellers push a low on heavy negative delta, fail, and reclaim the bar POC.',
          'Passive Absorption Fade / Bounce: Trade away from 🛡️ ABS↑ / 🧱 ABS↓ after the next candle confirms delta shift.',
        ],
      },
      {
        heading: 'Live Streaming & Scheduled EOD Capture',
        summary: 'Runs autonomously during market hours and captures the final closing auction every day.',
        bullets: [
          'Background Worker: Refreshes top liquid names every 180s during REGULAR hours (300s PRE/AH) with 30s silent UI polling.',
          'Order-Flow Tape: Real-time horizontal diff strip surfaces newly triggered high-conviction imbalances, traps & absorptions.',
          'EOD Close Scan: Captures 16:03 ET final closing auction + runs full 200-stock EOD universe scan in master_daily_update.sh.',
        ],
      },
    ],
  },
  {
    id: 'checklist',
    label: '3. 5-Step Execution Checklist',
    cards: [
      {
        heading: 'Step 1–3: Regime, Confluence & Location',
        summary: 'Never trade isolated order-flow prints in the middle of nowhere — anchor them to value.',
        bullets: [
          '1. Check Positive CVD Breadth KPI & Session Bias (INITIATIVE BUYING vs RESPONSIVE ROTATION).',
          '2. Verify AMT+GEX Confluence is A+ / A and ensure price is not slamming directly into a Call/Put Wall.',
          '3. Confirm location near Session VWAP, S-VPOC, 21D VAL/VAH, or an active projected IMB+ / IMB− zone.',
        ],
      },
      {
        heading: 'Step 4–5: Trigger, Invalidation & Targets',
        summary: 'Use bar-level invalidation so R:R stays asymmetric (target >= 1.8R).',
        bullets: [
          '4. Trigger on Delta Velocity (Δ/m) acceleration + On-Chart Marker (🟢 IMB+, 🪤 TRAP↑, 🛡️ ABS↑) holding the close.',
          '5. Place invalidation stop just beyond the active Stacked Imbalance zone / Absorption extreme and scale at T1 / T2 / nVPOC.',
        ],
      },
    ],
  },
];

export const MARKET_PROFILE_GUIDE_TABS = [
  {
    id: 'concepts',
    label: '1. AMT, 30m TPO & VP Concepts',
    cards: [
      {
        heading: 'Multi-Horizon Volume Profile & Migration',
        summary: 'Institutional Auction Market Theory across 5D, 21D, 63D, YTD, and 252D profiles.',
        bullets: [
          'Value Area (70% Vol): VAL (support/demand edge), VPOC (fairest accepted price magnet), VAH (supply/breakout threshold).',
          'VA Migration: Higher/Overlapping Higher VA confirms institutional accumulation; Lower VA warns against chasing bounces.',
          'Shapes: P-Shape (short covering / trend up), b-Shape (liquidation / trend down), D-Shape (balance), B-Shape (double dist).',
        ],
      },
      {
        heading: '30m TPO Structure (Periods A–M)',
        summary: 'Tracks how time is spent across 30-minute brackets using adaptive ATR + price-tier TPO tick scaling.',
        bullets: [
          'Initial Balance (IB = A+B): First hour range establishes equilibrium; IB extensions show initiative conviction.',
          'Anomalies: Single Prints (fast directional imbalances), Buying/Selling Tails, Poor High/Low (no excess), Unfinished Auctions.',
          'Session Halfback, Week High/Low, Naked TPO POCs, and Approaching AVWAP banners highlight live structural magnets.',
        ],
      },
      {
        heading: 'Dalton Opening Types (Conviction Hierarchy)',
        summary: 'Classifies the first 30–60 minutes (A & B periods) relative to prior Value Area to reveal who controls the bell.',
        bullets: [
          '🚀 Open-Drive (OD ↑/↓ · HIGHEST): Opens near extreme and drives immediately away with minimal tail — do not fade; buy/sell shallow pullbacks above/below A-midpoint.',
          '⚡ Open-Test-Drive (OTD ↑/↓ · HIGH): Tests a key level first, confirms rejection/demand, then drives strongly — second-highest trend conviction.',
          '🔄 Open-Rejection-Reverse (ORR ↑/↓ · MODERATE): Probes one way in A-period, then reverses back through the open in B-period — sweep & reclaim playbook.',
          '🌐 Open-Auction Out-of-VA (OA-Out · EVENT): Opens outside prior VA with two-sided rotation — watch acceptance vs 80% rule re-entry.',
          '⚖️ Open-Auction In-VA (OA-In · LOW): Rotational balance inside prior VA — fade extremes toward POC until a range break.',
        ],
      },
      {
        heading: 'Structural Strength & Options GEX Overlay',
        summary: 'Scores how heavily defended each VAL, VAH, and HVN node is, plus plots live gamma walls.',
        bullets: [
          'Level Strength (0–100): Scores volume density, multi-timeframe overlap & deflection bounces (FORTRESS / STRONG / MODERATE).',
          'Call/Put Walls & Max Pain: Overlaid directly on Composite VP and 30m TPO charts with line thickness by GEX notional.',
          'Composite Zoom & Full Chart: Drag/zoom inside Composite VP or toggle Full Chart (Esc to exit) for full-viewport inspection.',
        ],
      },
    ],
  },
  {
    id: 'playbooks',
    label: '2. Institutional AMT Playbooks',
    cards: [
      {
        heading: 'Trend & Breakout Setups',
        summary: 'High-conviction initiative playbooks when value migrates and price clears balance.',
        bullets: [
          '🚀 Balance Breakout (LVN): Breakout out of D-Shape balance through a Low Volume Node (air pocket) on expanding RVOL.',
          '📈 Higher VA Migration: Consecutive days shifting Value Area higher — ride pullbacks above rising 21D VAH / VPOC.',
          '📐 Approaching AVWAP / 🧲 Naked VPOC Magnet: Unrepaired prior VPOCs and major Anchored VWAPs attract price like magnets.',
        ],
      },
      {
        heading: 'Mean-Reversion & Structural Pullbacks',
        summary: 'High-R:R pullback entries against FORTRESS / STRONG High Volume Nodes.',
        bullets: [
          '🛡️ HVN / VAH Pullback: Uptrend pullback testing prior Balance High / HVN confluence with positive delta absorption.',
          '🧲 HVN / VAL Pullback: Pullback inside rising structure finding responsive buyers at Value Area Low + HVN support.',
          '🪤 Failed Auction Reclaim & 80% Rule: Break below/above prior VA that fails to accept (>2 consecutive 30m bars back inside).',
        ],
      },
      {
        heading: 'Live 45s Daemon & Footprint Bridge',
        summary: 'Continuously updated 30m TPO & VP posture with seamless transition into Order-Flow execution.',
        bullets: [
          'Live 45s Streaming: Market Profile Worker scans 349 liquid equities every 300s RTH & updates the AMT Auction Tape.',
          '👣 Footprint Handoff: Click "👣 Footprint" inside any card or workbench to verify real-time Bid×Ask imbalances at VAH/VAL!',
        ],
      },
      {
        heading: '🏛️ OTF (Institutions) vs. Day Traders (Locals)',
        summary: 'Identify who owns today’s tape using live 30m One-Timeframing, Rotation Factor, and Initiative vs. Responsive flow.',
        bullets: [
          '🏛️ OTF Controlled: Consecutive 30m periods holding higher lows (OTF Up ▲) or lower highs (OTF Down ▼), strong Rotation Factor (|RF| ≥ 3), Buying/Selling Tails, Single Prints, and Initiative Activity outside yesterday’s Value Area.',
          '⚖️ Day Traders / Rotational: Overlapping 30m bars (↔), flat RF near 0, Prominent POC magnet, Poor/Weak highs & lows, and repeated Session Half-Back crosses — fade IB/VAH/VAL edges toward POC.',
          '⚡ Filters & Invalidation: Filter directly with "🏛️ OTF Controlled" or "⚖️ Day Traders (Balance)" and track exact 30m One-Timeframing invalidation levels in the Live 30m TPO Inspector.',
        ],
      },
    ],
  },
  {
    id: 'checklist',
    label: '3. 5-Step AMT Execution Checklist',
    cards: [
      {
        heading: 'Step 1–3: Value, Day Type & Level Strength',
        summary: 'Establish the higher-timeframe auction context before zooming into intraday timing.',
        bullets: [
          '1. Confirm VA Migration Direction & Day Type (Trend / Double Dist / Normal Variation / Balance).',
          '2. Inspect Structural Level Strength — prioritize FORTRESS / STRONG VAL, VAH, or HVN levels.',
          '3. Check Traps & TPO Conflicts pills plus overhead Call Walls / Naked VPOC magnets.',
        ],
      },
      {
        heading: 'Step 4–5: Precision Timing & Trade Plan',
        summary: 'Combine macro Market Profile levels with micro Footprint confirmation.',
        bullets: [
          '4. Switch to "👣 Footprint" or "Deep Charting" at the target HVN / VAH / VAL / AVWAP zone to confirm absorption/imbalance.',
          '5. Respect exact Trade Plan Entry Zone, Invalidation Stop outside Value/Tail, and T1/T2 targets.',
        ],
      },
    ],
  },
];

export const INTRADAY_RADAR_GUIDE_TABS = [
  {
    id: 'concepts',
    label: '1. 23/5 Tape & SMC Signals',
    cards: [
      {
        heading: '23/5 Live Alpaca Tape Engine (15s)',
        summary: 'Continuously monitors Overnight (21:00–04:00), Premarket, Regular (09:30–16:00), and Afterhours sessions.',
        bullets: [
          'Near-Pivot Flash: Highlights liquid names Breaking Now or Coiling Imminently right beneath key daily/multi-week pivots.',
          'RVOL & Tape Velocity: Measures live intraday volume expansion relative to time-of-day norms.',
          'ONH / PMH / PML & VWAP: Benchmarks current tape location against overnight highs, premarket extremes, and session VWAP.',
        ],
      },
      {
        heading: 'SMC Liquidity Sweeps, FVG & IFVG Flips',
        summary: 'Automated Smart Money Concepts execution triggers on 5-minute intraday structure.',
        bullets: [
          'Liquidity Sweep (SSL / BSL): Brief stop-run beneath a key swing low (SSL) or above swing high (BSL) that snaps back.',
          'FVG (Fair Value Gap): 3-candle institutional displacement imbalance zone acting as pullback support/resistance.',
          'Bear Sweep + IFVG Flip: Price sweeps Buy-Side Liquidity, reverses hard, invalidating a prior bullish FVG into bearish supply (or vice-versa for Bull Sweep + IFVG).',
        ],
      },
      {
        heading: 'Configurable Multi-TF Chart Pattern Breakouts (5m–4H)',
        summary: 'Real-time geometric detection across 5m, 15m, 30m, 60m, 65m (6 equal RTH bars/day), 4H & ALL confluence.',
        bullets: [
          '⏱️ Configurable Pattern Timeframe Switcher: Toggle [ALL] [5m] [15m] [30m] [60m] [65m] [4H] directly above the playbook bar to update KPIs, pattern cards, and sparkline trendline overlays.',
          '🔺 Triangles & 🔻 Wedges + 🚩 Flags + ☕ Cups/Boxes: Detects Ascending/Symmetrical Triangles, Falling/Rising Wedges, Bull/Bear Flags, Cup & Handle, and Flat Box Breakouts with Breakout Pivot (BO) & Target (T).',
          '🔥 MTF Confluence Badges: Flags tickers aligning geometric patterns across multiple intraday/swing timeframes simultaneously.',
        ],
      },
      {
        heading: 'ORB & 30-Day RS Line Confluence',
        summary: 'Combines intraday micro triggers with daily institutional leadership.',
        bullets: [
          '15m ORB (Opening Range Breakout): First 15-minute high/low band establishing early RTH institutional control.',
          'Blue-Dot RS Leaders: Flags tickers printing fresh Relative Strength Line highs alongside intraday volume ignition.',
        ],
      },
    ],
  },
  {
    id: 'playbooks',
    label: '2. Intraday Execution Playbooks',
    cards: [
      {
        heading: 'Ignition & Continuation Setups',
        summary: 'Focus on liquid names with expanding RVOL above VWAP and clean multi-day structure.',
        bullets: [
          '⚡ Breaking Pivot + RVOL >= 1.5x: Momentum entry on tight spread clearance above PMH / 15m ORB High with rising VWAP.',
          '🔥 Pre-Market Gap & Hold: Holds above Premarket High / VWAP through the opening rotation without heavy upper wicks.',
        ],
      },
      {
        heading: 'SMC Reversal & Cross-Engine Confirmation',
        summary: 'Highest R:R intraday turns occur after stop runs confirm trapped positioning.',
        bullets: [
          '🪤 SSL Sweep + Bullish IFVG Flip: Wait for sweep reclaim + 5m IFVG close before entering against prior VWAP deviation.',
          'Cross-Check with Footprint & Market Profile: Confirm the sweep produced Trapped Sellers / Stacked Buy Imbalance near VAL/HVN.',
        ],
      },
    ],
  },
  {
    id: 'checklist',
    label: '3. 5-Step Intraday Risk Checklist',
    cards: [
      {
        heading: 'Step 1–3: Liquidity, Tape & Structure',
        summary: 'Avoid choppy illiquid traps by insisting on multi-factor alignment.',
        bullets: [
          '1. Filter for liquid leaders (RVOL expanding, clean spread) aligned with SPY/QQQ intraday VWAP regime.',
          '2. Verify catalyst/pivot proximity (Near Pivot Flash, PMH/ORB clearance, or confirmed Liquidity Sweep + IFVG Flip).',
          '3. Check if price is overextended from VWAP before chasing — favor first pullback to VWAP/FVG.',
        ],
      },
      {
        heading: 'Step 4–5: Execution & Discipline',
        summary: 'Intraday setups move fast — define hard invalidation before clicking buy.',
        bullets: [
          '4. Anchor stop just below the Sweep Low, ORB Low, FVG boundary, or Session VWAP.',
          '5. Scale partials into +1.5R / +2R spikes or opposing Market Profile VAH / Call Wall levels.',
        ],
      },
    ],
  },
];

export const RRG_SMA_GUIDE_TABS = [
  {
    id: 'brg',
    label: '1. Breadth RRG & Price vs Breadth',
    cards: [
      {
        heading: 'Internal Breadth RRG & Price vs Breadth Overlay',
        summary: 'Plots every Sector, Theme ETF, and Size Bucket using internal MA participation & slopes rather than price alone.',
        bullets: [
          'X-Axis (BR-Ratio, Center=100): Rolling 252D z-score of %>20/50/200 SMA, % rising 50/200 SMAs, and median MA spread vs benchmark.',
          'Y-Axis (BR-Momentum, Center=100): Velocity and slope acceleration of internal breadth — turns upward BEFORE price breaks out.',
          '📈 Price vs Breadth Toggle (Latest Bar): ○ Open circle = traditional Price JdK RS position · ● Solid head = Breadth (SMA) position · Dotted line (○ → ●) = divergence vector (green = Stealth Accum, red = Hollow Rally).',
        ],
      },
      {
        heading: 'The 4 Price vs Breadth Divergence States',
        summary: 'Exposes whether underlying stock participation is leading or lagging the headline ETF price (plus Cap-Wt vs Equal-Wt spread).',
        bullets: [
          '🟢 Stealth Accum (Bullish Divergence): Breadth Improving/Leading (or Y ≥ 100.5) while Price is still Lagging/Weakening (price_x < 99.7) — institutions quietly accumulating stocks before the ETF breaks out.',
          '🔴 Hollow Rally (Bearish Trap): Price looks strong (price_x ≥ 100.35 or CapW − EW ≥ 1.15) while underlying Breadth rolls over (Y ≤ 99.7) — mega-caps masking internal breakdown. Avoid chasing; tighten stops.',
          '💎 Broad Thrust (Aligned Bullish): Both Price and Breadth are in Leading / Improving — healthy, confirmed broad uptrend.',
          '⚠️ Sync Weak (Aligned Bearish): Both Price and Breadth are in Weakening / Lagging — confirmed broad distribution.',
        ],
      },
    ],
  },
  {
    id: 'presets',
    label: '2. Presets: Fresh Leading & Washout Bot',
    cards: [
      {
        heading: '🚀 Fresh Leading & 🔥 Stealth Accum',
        summary: 'One-click filter presets that isolate matching sectors/themes and dim the rest across the clockwise rotation cycle.',
        bullets: [
          '🚀 Fresh Leading (LEADING): Filters to quadrant === Leading (BR-Ratio X ≥ 100 AND BR-Mom Y ≥ 100) — outperforming and still accelerating. Prefer early Days in Quad (D1–D15 over D40+), avoid red Top Prob halo rings, and pick TIGHT / HEALTHY ATR Leader Stocks.',
          '🔥 Stealth Accum (STEALTH): Filters to STEALTH_ACCUM divergence — internal Equal-Wt breadth turning ahead of ETF price. Prime early-rotation long hunting ground.',
          '4-Preset Rotation Cycle: 🩸 Washout Bot (bottom turning) → 🔥 Stealth Accum (early rotation) → 🚀 Fresh Leading (confirmed uptrend) → ⚠️ Hollow Rally (late-stage trap).',
        ],
      },
      {
        heading: '🩸 Washout Bot & ⚠️ Hollow Rally',
        summary: 'Contrarian capitulation bottoms vs. late-stage distribution warnings calibrated across 50 years of CRSP data.',
        bullets: [
          '🩸 Washout Bot (WASHOUT) — triggers on ANY of 3 signals: (1) Bot Prob ≥ 50% (≥ 55% draws a bright green halo ring on the chart); (2) THRUST — % of stocks > 20D SMA snaps from < 30% to > 70% within 10 bars (Zweig-style buying surge); (3) BULL_DIV — group price within 0.8% of 60D low while % > 50D SMA already rebounded +12%+ off its 40D low.',
          'How to trade Washout Bot: Watch for a highlighted tail curling upward/clockwise out of Lagging → Improving for high-R:R reversal swings.',
          '⚠️ Hollow Rally (HOLLOW): Filters to HOLLOW_RALLY divergence OR Top Prob ≥ 55% (red halo ring) — narrow leadership / exhaustion risk. Tighten stops, take profits, or pair short vs. Stealth Accum longs.',
        ],
      },
    ],
  },
  {
    id: 'playbook',
    label: '3. MTF & Rotation Playbooks',
    cards: [
      {
        heading: 'Daily × Weekly MTF Confluence & Vector Crossing ETA',
        summary: 'Combines Weekly swing regime with Daily breadth acceleration and 3-bar projected trajectories.',
        bullets: [
          '🔥 D+W Lead / 🎯 D:Impr·W:Lead: Highest-conviction trend continuation and pullback-turn entries aligned across both timeframes.',
          '🧭 Next-Turn Vectors & Crossing ETA: Estimates how many bars remain before a sector crosses into Leading (~2d, ~4d, etc.).',
          '▶ Play Rotation Replay: Animate the 25-bar History Scrub at 1x/2x speed to watch clockwise capital flow live.',
        ],
      },
      {
        heading: 'Executive Rotation Desk & ATR Risk Guard',
        summary: 'Distills top Rotating-IN / OUT sectors, Long-Short Pair Trades, and Best 5 Stocks with defined risk.',
        bullets: [
          'ATR Extension Guard (TIGHT / HEALTHY / EXTENDED): Prevents chasing leaders stretched > 2.0 ATR above 20 SMA.',
          'Actionable Trade Plans: Auto-computes Entry, Stop (under MA20/ATR), 1.8R Target 1, and 3.2R Target 2.',
        ],
      },
    ],
  },
  {
    id: 'confluence',
    label: '4. 50Y Proof & Cross-Engine Sync',
    cards: [
      {
        heading: 'Cross-Engine Constituents & Leaders',
        summary: 'Joins Wyckoff Phases, Market Profile Value Area, Squeeze Radar, Footprint CVD, and Options Walls zero-latency.',
        bullets: [
          'WK:C/D/E (Wyckoff Phase), AMT:HiVA (Higher Value Area), SQZ:↑ (TTM Squeeze), FP:Bull (Footprint Order Flow), CW:$... (Call Wall).',
          'Live RTH Breadth Pulse: During 23/5 sessions, overlays fresh intraday quotes onto daily SMAs for live quadrant positions.',
        ],
      },
      {
        heading: '50-Year Survivorship-Free CRSP & Locked Holdout',
        summary: 'Strict 1976–2009 Dev, 2010–2018 Val, and unseen 2019–2026 Holdout proof with k-NN historical analogs.',
        bullets: [
          '2-Tier Causal Turn Signals (EARLY_WARN & CONFIRMED): Uses causal rolling quantiles without lookahead leakage.',
          'UC10 Walk-Forward Leader Backtest & CRSP Analogs: Quantifies real historical forward returns when buying top breadth leaders.',
        ],
      },
    ],
  },
];

export const STAGE_CANSLIM_GUIDE_TABS = [
  {
    id: 'substages',
    label: '1. 12 Sub-Stages & Bases',
    cards: [
      {
        heading: 'Stan Weinstein 12-Sub-Stage Cycle (1A to 4C)',
        summary: 'Maps weekly 10W / 30W moving averages, slope, Mansfield RS, and 10W support vs overhead resistance.',
        bullets: [
          'Stage 1C & 2A (Ignition): Price breaks above flat/rising 30W MA as Mansfield RS flips positive — primary institutional entry window.',
          'Stage 2B (10W MA Reload): Orderly pullback to rising 10W MA support from above — distinct from Stage 3A testing declining 10W MA from below.',
          'Stage Transitions: Automatically flags fresh shifts like 🔥 1C → 2A FRESH IGNITION and ⚠️ 2C → 3A TOPPING SHIFT.',
        ],
      },
      {
        heading: 'Structural Base Counter & Patterns',
        summary: 'Counts real consolidation bases separated by ≥18% thrusts since the last Stage 4 reset (>=32% below 200 SMA).',
        bullets: [
          'Base 1–2 (Early Cycle): Highest reward/risk leadership breakouts; Base 4+ warns of late-stage crowding and tighter stops.',
          'Pattern Detection: Separates High-Tight Flag, 3-Weeks-Tight (3WT), Flat Base (<15%), Double Bottom, and Cup-with-Handle.',
        ],
      },
    ],
  },
  {
    id: 'canslim',
    label: '2. True CANSLIM & Market M',
    cards: [
      {
        heading: 'Zero-Placeholder Fundamental Engine (C · A · N · S · L · I)',
        summary: 'Uses cached SEC/Yahoo quarterly EPS & Revenue YoY growth, 3Y CAGRs, ROE, institutional float %, and real IBD-style 1–99 RS Rating.',
        bullets: [
          'C & A: Requires real YoY EPS/Sales acceleration and ROE ≥17%. Displays N/A cleanly when filings are unavailable (no synthetic defaults).',
          'L (RS Rating 1–99): Cross-sectional percentile across the liquid universe weighting 3M (40%), 6M (20%), 9M (20%), and 12M (20%) performance.',
          'Earnings Guard: Flags ⚠️ EARN ≤7D whenever next scheduled earnings fall within 7 days so breakouts avoid binary gap risk.',
        ],
      },
      {
        heading: 'True Market Direction (M) & O\'Neil Distribution Days',
        summary: 'Evaluates SPY & QQQ Weinstein Stage alongside trailing 25-day institutional Distribution Days (down ≥0.2% on higher volume).',
        bullets: [
          'Confirmed Uptrend (5/5 pts): SPY & QQQ healthy above 50 SMA with low distribution count.',
          'Uptrend Under Pressure / Market in Correction: Automatically tightens CANSLIM M score when distribution reaches 4–6+ days.',
        ],
      },
    ],
  },
  {
    id: 'vcp',
    label: '3. VCP, U&R & ATR Guard',
    cards: [
      {
        heading: 'Minervini VCP Coils, Forming Bases & U&R Shakeouts',
        summary: 'Tracks progressive contraction depth dampening, ascending higher lows inside T1, and Volume Dry-Up (VDU ≤70% of 50D avg).',
        bullets: [
          'Certified VCP vs Forming VCP: Certified requires terminal wave ≤8.5%; Forming highlights early T1/T2 coils tightening toward pivot.',
          'U&R Shakeout: Catches price undercutting a base low by 0.5–4.5% and snapping back to close above support for early low-risk entries.',
        ],
      },
      {
        heading: 'ATR Extension Guard & Dynamic Sizing',
        summary: 'Prevents chasing vertical runs by measuring ATR14 distance above 21 EMA and 50 SMA.',
        bullets: [
          'OPTIMAL (≤2.0 ATR above 21 EMA) & ELEVATED (2.0–3.5 ATR): Full 1.0% risk budget on 50%/30%/20% O\'Neil scale-in tiers.',
          'OVEREXTENDED (>3.5 ATR above 21 EMA): Auto-switches playbook to 25–33% Pilot Size or advises waiting for a 10W MA / AVWAP reset.',
        ],
      },
    ],
  },
  {
    id: 'confluence',
    label: '4. Multi-Engine & Live RTH',
    cards: [
      {
        heading: 'Cross-Engine Institutional Confluence',
        summary: 'Joins Wyckoff Phase (C/D/E), Market Profile AMT (Higher VA), Footprint Order Flow (+Net Delta), RRG_SMA Sector Quadrant, and Options GEX Walls.',
        bullets: [
          'Multi-Engine A+ Filter: Surfaces stocks confirmed across ≥3 independent institutional engines simultaneously.',
          'Overhead Call Wall Alert: Warns when a heavy Options Call Wall sits within +3% above spot/pivot.',
        ],
      },
      {
        heading: 'Live RTH Breakout Overlay & Scope Switch',
        summary: 'Compare Liquid Leaders (Top ~250 high-dollar-volume stocks) or the original Core 38 preset, with live Projected Full-Day RVOL.',
        bullets: [
          '🔥 LIVE BREAKOUT: Live RTH price 0–5% above pivot with elapsed-time-normalized Projected RVOL ≥1.25x.',
          'Deep-Links: Jump straight from any Stage + CANSLIM row or modal into Deep Chart, Market Profile, or Footprint Order-Flow.',
        ],
      },
    ],
  },
];

export const RRG_DASHBOARD_GUIDE_TABS = [
  {
    id: 'benchmarks',
    label: '1. Benchmarks & Replay',
    cards: [
      {
        heading: 'Multi-Benchmark Switcher (SPY · RSP · QQQ · IWM)',
        summary: 'Test true sector leadership without mega-cap weighting distortion by switching the JdK RS denominator live.',
        bullets: [
          'vs SPY (Cap-Wt S&P 500): Classic institutional benchmark across Daily, Weekly, Monthly & 15m Intraday.',
          'vs RSP (Equal-Wt S&P 500): Strips NVDA/AAPL/MSFT concentration so broad sector participation stands out.',
          'vs QQQ / IWM: Compare defensive or cyclical sectors directly against Nasdaq Tech or Russell Small Caps.',
        ],
      },
      {
        heading: '▶ Replay Scrubber, +3B Forecast & Solo Focus',
        summary: 'Animate the trailing 15 sessions step-by-step and project directional quadrant crossings ahead of the crowd.',
        bullets: [
          '▶ Replay: Steps through historical rotation paths to spot clockwise waves leaving Lagging/Weakening.',
          '🧭 +3B Forecast: Shows 3-bar projected vector coordinates & Crossing ETA (e.g., → Leading ~2d).',
          '🎯 Solo Focus & ⛶ Full Chart: Isolate any single sector trail or expand the RRG canvas full-width.',
        ],
      },
    ],
  },
  {
    id: 'triplecheck',
    label: '2. Price × Breadth × Options',
    cards: [
      {
        heading: 'Triple-Confirmed Institutional Flow',
        summary: 'Cross-verifies Price ETF RRG against Equal-Weight Internal Breadth (RRG_SMA) and live Options Dealer Flow ($Δ & GEX).',
        bullets: [
          '🟢 Triple Confirmed: Price RRG Leading/Improving + Breadth RRG Leading/Improving + Bullish Options Call/$Δ flow.',
          '🔥 Stealth Accumulation: Price ETF still lagging while Internal Breadth + Options Call Buyers quietly accumulate.',
          '⚠️ Hollow / Bearish Divergence: ETF price still high while Equal-Weight breadth and Options Net Δ turn negative.',
        ],
      },
    ],
  },
  {
    id: 'pairs',
    label: '3. MTF & Pair Trades',
    cards: [
      {
        heading: 'Options-Confirmed Relative Pair Trades',
        summary: 'Pairs top Options-Confirmed Leading/Improving ETFs against Bearish-Divergence Weakening/Lagging ETFs.',
        bullets: [
          'Long / Short Spreads: Highlights ΔX Ratio spread and Options Net Δ divergence so pair hedges stay market-neutral.',
          'Click any Pair Card to focus & inspect both sides immediately on the RRG chart.',
        ],
      },
    ],
  },
  {
    id: 'picks',
    label: '4. Actionable Picks & Deep-Links',
    cards: [
      {
        heading: 'PBPE Breakout Probability, Ext & ATR Trade Plans',
        summary: 'Every stock card inside MTF Leaders, Emerging Leaders, Mean-Reversion, and Overextended Watch includes risk-defined execution levels.',
        bullets: [
          'PBPE XX% & 🎯 Filter PBPE ≥ 65%: Auto-scores multi-pillar Breakout Probability right on the picks cards.',
          'Ext (IDEAL / NORMAL / EXTENDED) & ATR Guard: Flags vertical moves vs 50-SMA / 21-EMA and warns if Earnings fall within ≤7d.',
          'Deep-Links: Jump straight to Deep Chart, Market Profile (MP), or Footprint Order-Flow (FP) from any stock card.',
        ],
      },
    ],
  },
];

export const RS_LINE_SCANNER_GUIDE_TABS = [
  {
    id: 'core_rs',
    label: '1. Core RS & Blue Dots',
    cards: [
      {
        heading: 'IBD RS Rating (1–99) & RS Alpha Score',
        summary: 'Ranks every stock by weighted 1-year relative outperformance vs. S&P 500 (SPY).',
        bullets: [
          'RS Rating ≥ 85–99 marks true institutional leaders outperforming 85%–99% of the market.',
          'RS Alpha combines RS Rating, 52W RS High Proximity, Blue Dot Lead %, Mansfield RS, and Base Pattern quality.',
        ],
      },
      {
        heading: '🔵 Blue Dot Pivots & Dual Benchmark Highs',
        summary: 'William O’Neil / MarketSurge signature signal when Relative Strength leads price.',
        bullets: [
          'Blue Dot Pivot: RS Line hits a 52-week high (≥98.5% of RS peak) while price is still <98% of its 52W high.',
          '🚀 Dual SPY & QQQ RS High confirms leadership against both broad S&P 500 and Nasdaq-100 growth.',
        ],
      },
      {
        heading: 'Mansfield RS & Zero-Line Slope',
        summary: 'Stan Weinstein relative momentum oscillator normalized to its 52-week SMA.',
        bullets: [
          'Positive Mansfield RS (>0%) shows outperformance vs. 52W baseline; 5W Slope measures fresh momentum acceleration.',
        ],
      },
    ],
  },
  {
    id: 'rs_trend',
    label: '2. RS Line Trend Engine',
    cards: [
      {
        heading: 'RS Moving Average Stack (4W / 10W / 40W)',
        summary: 'Treats the RS Line itself as a trend chart — separating sustained leadership from one-week news spikes.',
        bullets: [
          'Stack✓: True when RS > RS-4W > RS-10W > RS-40W with rising RS-10W and RS-40W slopes.',
          'Nw>10W Streak: Consecutive weeks the RS line has closed above its RS-10W (50d) Moving Average (amber dashed line on sparkline).',
        ],
      },
      {
        heading: 'RS Trend Regimes & Downtrend Line Breaks',
        summary: 'Classifies the exact phase of the RS curve across all 52 weeks.',
        bullets: [
          '🚀 RS Power Trend: Stacked RS MAs + strong 13W slope + smooth institutional progression.',
          '⚡ RS DTL Breakout (Gold Line): RS curve breaks above a multi-week descending trendline — often 1–3 weeks before price breaks out.',
          '🔥 RS Tight Coil / 🌱 RS Turnaround: Tight RS consolidation above rising RS-10W or fresh reclaim above RS-10W.',
          '⚠️ RS Rolling Over: Price may still hover near highs while RS drops below RS-10W with negative acceleration (early distribution warning).',
        ],
      },
      {
        heading: 'Smoothness (R²) & Velocity Acceleration',
        summary: 'Quantifies institutional accumulation persistence on the RS line.',
        bullets: [
          '13W R² (0.00–1.00): Measures linear trend cleanliness; ≥0.70 flags steady institutional accumulation rather than erratic spikes.',
          '▲▲ Accel / ▲ Steady / ▼ Fading compares 4W RS ROC vs. 13W RS ROC weekly pace.',
        ],
      },
    ],
  },
  {
    id: 'pivots_volume',
    label: '3. Pivots, Live Radar & Volume',
    cards: [
      {
        heading: 'MarketSurge Patterns & Risk Rules',
        summary: 'Actionable pivot prices and strict risk discipline for bases.',
        bullets: [
          '☕ Cup & Handle / Cup Base: Quantifies cup depth (8%–42%) and tight handle (≤15%) to pinpoint official Buy Points.',
          '5% Buy Zone & −7.5% Stop: Avoid chasing extended entries >5% above pivot; respect mechanical stop protection.',
        ],
      },
      {
        heading: '🔥 Live High-Conviction Pivot Radar',
        summary: 'Real-time alert strip tracking liquid (≥2M avg vol) names approaching or breaking pivots.',
        bullets: [
          'Combines live RTH distance-to-pivot with Volume Surge, VSA demand, Value Area migration, and POC migration.',
        ],
      },
      {
        heading: 'Daily Liquidity, ADR% Personality & Zacks',
        summary: 'Position sizing and catalyst guardrails built directly into every row.',
        bullets: [
          'Daily Vol (50D) & Dollar Vol filters ensure institutional liquidity.',
          'ADR% Personality (Ross Haber) & Earnings Countdown (≤14d guard) prevent oversized gap exposure.',
        ],
      },
    ],
  },
  {
    id: 'workflow',
    label: '4. 5-Step Execution Checklist',
    cards: [
      {
        heading: 'Step 1–3: Dual Trend + RS Line Alignment',
        summary: 'Combine price health with RS Line trend persistence before sizing up.',
        bullets: [
          '1. Start with Strategy Presets: 🚀 RS Power Trend, ⚡ RS DTL Breakout, or 🔵 Blue Dot Pivots (3D).',
          '2. Verify BOTH Trend Meter ≥70 (price stacked above MAs) AND RS Line Trend (R² ≥0.60, ▲▲ Accel or Stack✓).',
          '3. Check Mansfield RS > 0% and confirm amber RS-10W MA is rising underneath the 52W RS sparkline.',
        ],
      },
      {
        heading: 'Step 4–5: Pivot Precision & Chart Confirmation',
        summary: 'Execute near low-risk base pivots with institutional volume confirmation.',
        bullets: [
          '4. Target entries inside −5% to +3% of MS Buy Point with RVOL ≥ 1.4x (🔥) or tight institutional ADR ≤4%.',
          '5. Click any ticker to open the Split-Screen / 4-Pane Inspector and confirm clean base tightening + earnings runway.',
        ],
      },
    ],
  },
  {
    id: 'sector_theme_etf',
    label: '5. Sectors, Themes & Breadth RS',
    cards: [
      {
        heading: 'Sector / Theme Filters & 🏆 Leading Groups Only',
        summary: 'Focus on William O’Neil’s rule: buy leading stocks inside leading industry groups.',
        bullets: [
          'Canonical 11 GICS Sectors & 20+ RRG Themes filter the entire stock universe alongside Daily Volume & RVOL.',
          '🏆 Leading Groups Only keeps stocks whose Sector ranks Top 4/11 OR Theme ranks Top 7/26 by Price or Breadth Alpha.',
          'Hover any stock ticker to inspect its live Sector Rank (#/11) and Theme Rank (#/26).',
        ],
      },
      {
        heading: '🦅 42-ETF Bird’s-Eye View & Drill-Down',
        summary: 'Rank all 11 Sector ETFs, 26 Theme ETFs, and 5 Indexes side-by-side (leaders & laggards).',
        bullets: [
          'Stock floors (RS ≥80, Daily Vol) are bypassed in ETF mode so you see the complete market rotation map.',
          'Click → Stocks on any Sector or Theme ETF row to jump straight back to its constituent stocks.',
        ],
      },
      {
        heading: 'Price RS vs. SMA Breadth RS & Stealth Accumulation',
        summary: 'Compare ETF Price Relative Strength (vs SPY) against RRG_SMA constituent participation (% > 20/50/200 SMA).',
        bullets: [
          '🟢 Stealth Accum (Breadth Alpha ≥ +18 above Price Alpha): Internal stocks are turning up BEFORE the ETF breaks out.',
          '🔴 Hollow Rally (Price Alpha ≥ +18 above Breadth Alpha): Only a few mega-caps lift the ETF — narrow participation warning.',
          'Dynamic Top 3 Playbook weighs fresh 4W RS acceleration, RS DTL breakouts, Blue Dot Today, and live flashing pivot alerts without a 99-ceiling tie pileup.',
        ],
      },
      {
        heading: '🧭 Rotation Lifecycle Radar & Next-Leader Score',
        summary: 'Classifies all 37 Sector & Theme ETFs into 5 actionable rally stages (click any card to filter, or click a ticker chip to drill into its constituent stocks).',
        bullets: [
          '🚀 Accelerating Leader: High Price/Breadth RS with holding or accelerating 4W momentum.',
          '🌱 Early Emerging: Breadth Leading/Improving with turning momentum or Stealth Accum.',
          '🎯 Next Rally Leader: Strong breadth thrust (Y ≥ 101.0, 20d% ≥ 28%) while price bases — ranked by Next-Leader Score (1–99).',
          '😮‍💨 Tiring / Exhausting: Prior 13W/Price leaders fading on 4W RS and breadth weakening.',
          '🧊 Lagging / Avoid: Weak Price & Breadth RS lagging SPY.',
          '5D Velocity (Δ20d/Δ50d), 🗺️ 2×2 Price vs Breadth Quadrant Map, Top 2 Stock Drivers, Cross-Engine Confluence (Options Flow, ICT A+, Squeeze), and on-demand 📨 Telegram Brief are all built directly into Bird’s-Eye ETF mode.',
        ],
      },
    ],
  },
];

export const ICT_GUIDE_TABS = [
  {
    id: 'concepts',
    label: '1. Core ICT Concepts & PD Arrays',
    cards: [
      {
        heading: 'Liquidity Pools & Sweeps (BSL / SSL)',
        summary: 'Institutions accumulate size by triggering clustered retail stops above Equal Highs (BSL) or below Equal Lows (SSL) before reversing.',
        bullets: [
          'EQH (BSL) / PDH / PWH: Buy-Side Liquidity resting above obvious highs — targets for Longs or stop-hunt sweep zones for Shorts.',
          'EQL (SSL) / PDL / PWL: Sell-Side Liquidity resting below obvious lows — swept before Smart Money launches upside displacement.',
          'Draw on Liquidity (DOL): The next unmitigated opposing liquidity pool anchoring T1 and T2 runner targets.',
        ],
      },
      {
        heading: 'FVGs, Inverse FVGs, Order Blocks & Breakers',
        summary: 'Institutional footprints left behind during displacement moves that act as magnets and launchpads on revisit.',
        bullets: [
          'BISI / SIBI FVG + CE (50%): 3-candle imbalance zone; holding Consequent Encroachment (50% midpoint) confirms order-flow control.',
          'Inverse FVG (IFVG): When price closes decisively through an opposing FVG, trapped traders fuel a polarity-flip continuation.',
          'Order Block & Breaker / Unicorn: Last opposing candle before displacement; if broken, it flips to a Breaker — overlapping an FVG forms an A++ Unicorn.',
        ],
      },
      {
        heading: 'Premium / Discount, OTE & WRONG_PD_ZONE Veto',
        summary: 'Institutional rule: buy strictly in Discount (<50% Equilibrium) and sell/short strictly in Premium (>50% Equilibrium).',
        bullets: [
          'Equilibrium (50%): Fair-value midpoint between the external dealing range High and Low.',
          'Optimal Trade Entry (OTE): 61.8%–78.6% retracement pocket (70.5% sweet spot) aligned with an FVG or Order Block.',
          'WRONG_PD_ZONE Veto (-14 pts): Blocks A++ grading when chasing Longs ≥72% Premium or shorting ≤28% Discount.',
        ],
      },
      {
        heading: 'NWOG & NDOG Opening Gaps + SMT Divergence',
        summary: 'Intermarket non-confirmation and algorithmic opening gaps reveal institutional sponsorship.',
        bullets: [
          'NWOG / NDOG (50% CE): New Week & New Day Opening Gaps act as magnetic fair-value draw targets until filled.',
          'Bullish SMT Divergence (vs SPY/QQQ): Index makes a Lower Low while the stock holds a Higher Low (accumulation).',
          'Bearish SMT Divergence (vs SPY/QQQ): Index makes a Higher High while the stock prints a Lower High (distribution).',
        ],
      },
    ],
  },
  {
    id: 'playbooks',
    label: '2. Backtest-Calibrated Playbooks & Vetoes',
    cards: [
      {
        heading: 'Top Empirically Validated ICT Models (300 Stocks / 85,942 Bars)',
        summary: 'Backtesting across 300 liquid equities proved which ICT combinations produce real expectancy vs retail traps.',
        bullets: [
          'ICT 2022 Model (Sweep → MSS → PD Retrace + Reaction Close): Long PF 1.35 (+0.74% 5D, +0.153R at 2.2R) — 5.6x stronger than entering falling knives without reaction confirmation.',
          'Turtle Soup (SSL/BSL Sweep Reclaim): Long PF 1.31–1.38 (57.4% WR) in Discount; Short PF 1.23 (56.8% WR) strictly when HTF Bearish.',
          'IFVG Flip (≥1.15x RVol + Reaction Close): +0.116R expectancy at 2.2R on decisive trapped-gap inversions.',
        ],
      },
      {
        heading: 'Mandatory Automated Risk Vetoes',
        summary: 'Hard algorithmic guardrails penalize low-expectancy traps automatically.',
        bullets: [
          'COUNTER_HTF_SHORT_VETO (-24 pts): Shorting BSL sweeps or Unicorns above a rising >50SMA yielded PF 0.82–0.96 in backtests — flagged & penalized.',
          'WRONG_PD_ZONE (-14 pts): Buying deep Premium (≥72%) or shorting deep Discount (≤28%) is downgraded and blocked from A++.',
          'NO_REACTION_CLOSE (-12 pts): Tapping an FVG/OB without a confirming green/red close cuts expectancy ~5x.',
          'POOR_DOL_RR (-14 pts): Setups offering <1.5R to the nearest Draw on Liquidity are automatically downgraded.',
        ],
      },
    ],
  },
  {
    id: 'execution',
    label: '3. Execution Checklist, AMD & Killzones',
    cards: [
      {
        heading: 'Power of Three (AMD) & Multi-Timeframe Alignment',
        summary: 'Weekly & Daily Open act as the accumulation/manipulation pivot before expansion.',
        bullets: [
          'Accumulation → Manipulation (Judas Swing): Opening sweep below Weekly Open into Discount SSL sets up Bullish expansion.',
          'Distribution / Expansion: Riding displacement toward opposing BSL (EQH / PDH / PWH) once HTF Daily & Weekly align.',
        ],
      },
      {
        heading: 'NY Killzones, Silver Bullet & 20-Min Algorithmic Macros',
        summary: 'Switch to 5m, 15m, or 1H inside the ICT Workbench to execute during institutional delivery windows.',
        bullets: [
          'NY AM Killzone (08:30–11:00 ET) & AM Silver Bullet (10:00–11:00 ET): Highest-probability morning displacement FVGs.',
          'NY PM Silver Bullet (14:00–15:00 ET): Afternoon algorithmic repricing targeting session HOD/LOD liquidity.',
          '20-Min Macro Windows (ET): 08:50–09:10 · 09:50–10:10 · 10:50–11:10 · 11:50–12:10 · 13:10–13:40 · 14:50–15:10 · MOC 15:15–15:45.',
          'Price-Ordered PD Array Ladder: Ranks Overhead Premium/BSL magnets above Live Spot and Underfoot Discount/SSL support below.',
        ],
      },
    ],
  },
];

export const WYCKOFF_GUIDE_TABS = [
  {
    id: 'phases',
    label: '1. Phases A–E & Core Structure',
    cards: [
      {
        heading: 'Wyckoff 5-Phase Cycle (A → E)',
        summary: 'Maps institutional accumulation & distribution footprints across the complete market cycle.',
        bullets: [
          'Phase A (Stopping): Selling Climax (SC), Automatic Rally (AR), Secondary Test (ST) halt the prior trend and define the base.',
          'Phase B (Cause / Absorption): Smart money builds inventory between support and resistance while soaking up supply.',
          'Phase C (Test): Springs (bear traps below support) or UTADs (bull traps above resistance) flush weak hands before markup/markdown.',
          'Phase D & E: Signs of Strength (SOS), Last Point of Support (LPS/BUEC), and Phase E Trend Expansion.',
        ],
      },
      {
        heading: 'The Creek, The Ice & P&F Cause Targets',
        summary: 'Measures horizontal Cause (base duration) to project vertical Effect (Point & Figure price objectives).',
        bullets: [
          'The Creek (Resistance): Wavy resistance ceiling of an accumulation range — a decisive SOS Jump Across the Creek triggers markup.',
          'The Ice (Support): Structural demand floor holding the base — a Spring reclaims below The Ice on strong closing range.',
          'P&F Target: Quantifies Cause bars & accumulation range width into institutional upside/downside projections.',
        ],
      },
      {
        heading: 'Weis Wave VSA & Effort vs. Result',
        summary: 'Audits whether institutional volume expands in the direction of price progress.',
        bullets: [
          'Up/Down Volume Flow Ratio: Compares cumulative buying wave volume vs. selling wave volume inside the base.',
          'RVOL & Absorption: Expanding RVOL on up-bars with tightening pullback volume confirms Composite Operator absorption.',
        ],
      },
    ],
  },
  {
    id: 'playbooks',
    label: '2. Setup Playbooks & Phase E Filters',
    cards: [
      {
        heading: 'Core Accumulation Setups (Phase C & D)',
        summary: 'Use the Phase & Setup pills to isolate high-conviction institutional accumulation entries.',
        bullets: [
          '🌱 Spring (Phase C Test): Sharp shakeout below support that snaps back inside range with rising Effort/Result.',
          '🚀 SOS Breakouts (Phase D): High-volume impulse bar clearing The Creek resistance with clean closing strength.',
          '🎯 BUEC / LPS (Back Up to Edge of Creek): Controlled low-volume pullback retesting former Creek resistance as new support.',
        ],
      },
      {
        heading: 'Distribution & Dual Spotlights',
        summary: 'Compare top bullish accumulation vs. bearish distribution risk at a glance.',
        bullets: [
          '🚨 UTAD / SOW Warnings: Upthrust After Distribution traps or Sign of Weakness breakdowns cracking below The Ice.',
          'Dual Spotlight Arena: Surfaces the #1 Accumulation Leader and #1 Distribution Warning across the entire scanned universe.',
        ],
      },
      {
        heading: 'Phase E Sub-Playbooks (Trend Continuation)',
        summary: 'Select ⚡ Phase E: Trend to filter runaway markup leaders by actionable entry structure.',
        bullets: [
          'Stepping Stone & Healthy Early Markup: Fresh re-accumulation bases pausing constructively without climax exhaustion.',
          'AVWAP / HVN Pullback & Pilot Size: Pullbacks to anchored VWAP or High Volume Nodes vs. partial starter sizing.',
          '⚠️ Climax — Do Not Chase & Rejection Candle vs. Clean Bar: Separates extended exhaustion bars from healthy trend closes.',
        ],
      },
    ],
  },
  {
    id: 'checklist',
    label: '3. 5-Step Execution Checklist & Workbench',
    cards: [
      {
        heading: 'Steps 1–3: Market Posture, Filtering & Confluence',
        summary: 'Align every individual ticker setup with the Composite Operator macro breadth regime.',
        bullets: [
          '1. Check the Accumulation vs. Distribution Breadth Bar across all MCAP >= $2B & Avg Vol > 2M equities.',
          '2. Filter by Phase C/D/E KPI cards and sort by Wyckoff Score, Vol Flow, P&F Gain %, or Creek Proximity.',
          '3. Confirm Effort vs. Result bias, Cause Bars, and Positive Up/Down Volume Flow before committing size.',
        ],
      },
      {
        heading: 'Steps 4–5: Schematic Audit, Stops & Copy Ticket',
        summary: 'Click any card or table row to launch the interactive Wyckoff Command Workbench.',
        bullets: [
          '4. Switch horizons (90D / 180D / 1Y / BASE) to audit The Creek, The Ice, Weis Wave delta, and schematic annotations (or launch Deep Chart).',
          '5. Anchor invalidation strictly under the Spring/LPS/Ice level, verify asymmetric R:R to T1 and P&F Target, and click Copy Ticket.',
        ],
      },
    ],
  },
];

export default function TerminalInfoGuide({
  title,
  accentColor = '#38bdf8',
  tabs = [],
  onClose,
}) {
  const [activeIdx, setActiveIdx] = useState(0);
  const currentTab = tabs[activeIdx] || tabs[0];
  if (!currentTab) return null;

  return (
    <div
      data-testid="terminal-info-guide-panel"
      style={{
        background: 'linear-gradient(155deg, rgba(15, 23, 42, 0.96), rgba(6, 10, 18, 0.98))',
        border: `1px solid ${accentColor}55`,
        borderRadius: '12px',
        padding: '0.95rem 1.05rem',
        display: 'flex',
        flexDirection: 'column',
        gap: '0.8rem',
        boxShadow: `0 10px 30px rgba(0, 0, 0, 0.45), 0 0 0 1px ${accentColor}1f`,
      }}
    >
      <div
        style={{
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'center',
          flexWrap: 'wrap',
          gap: '0.6rem',
          paddingBottom: '0.55rem',
          borderBottom: '1px solid rgba(148, 163, 184, 0.16)',
        }}
      >
        <div
          style={{
            display: 'flex',
            alignItems: 'center',
            gap: '0.45rem',
            fontWeight: 900,
            fontSize: '0.88rem',
            color: '#f8fafc',
            fontFamily: 'monospace',
          }}
        >
          <Info size={15} color={accentColor} />
          <span>{title}</span>
        </div>

        <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.35rem', alignItems: 'center' }}>
          {tabs.map((t, idx) => {
            const active = idx === activeIdx;
            return (
              <button
                key={t.id}
                type="button"
                onClick={() => setActiveIdx(idx)}
                style={{
                  background: active ? `${accentColor}28` : 'rgba(15, 23, 42, 0.78)',
                  border: `1px solid ${active ? accentColor : 'rgba(148, 163, 184, 0.25)'}`,
                  color: active ? accentColor : '#cbd5e1',
                  borderRadius: '7px',
                  padding: '0.28rem 0.62rem',
                  fontSize: '0.72rem',
                  fontWeight: 800,
                  fontFamily: 'monospace',
                  cursor: 'pointer',
                }}
              >
                {t.label}
              </button>
            );
          })}

          {onClose && (
            <button
              type="button"
              onClick={onClose}
              style={{
                background: 'rgba(30, 41, 59, 0.75)',
                border: '1px solid rgba(148, 163, 184, 0.28)',
                color: '#cbd5e1',
                borderRadius: '7px',
                padding: '0.28rem 0.55rem',
                fontSize: '0.72rem',
                fontWeight: 800,
                fontFamily: 'monospace',
                cursor: 'pointer',
                display: 'inline-flex',
                alignItems: 'center',
                gap: '3px',
              }}
            >
              <X size={13} /> Close
            </button>
          )}
        </div>
      </div>

      <div
        style={{
          display: 'grid',
          gridTemplateColumns: 'repeat(auto-fit, minmax(265px, 1fr))',
          gap: '0.75rem',
        }}
      >
        {currentTab.cards.map((card, cIdx) => (
          <div
            key={cIdx}
            style={{
              background: 'rgba(9, 13, 22, 0.85)',
              border: '1px solid rgba(148, 163, 184, 0.16)',
              borderRadius: '9px',
              padding: '0.75rem 0.85rem',
              display: 'flex',
              flexDirection: 'column',
              gap: '0.42rem',
            }}
          >
            <strong style={{ fontSize: '0.79rem', color: accentColor, fontFamily: 'monospace' }}>
              {card.heading}
            </strong>
            <p style={{ margin: 0, fontSize: '0.73rem', color: '#e2e8f0', lineHeight: 1.42 }}>
              {card.summary}
            </p>
            <ul
              style={{
                margin: 0,
                paddingLeft: '1.05rem',
                display: 'flex',
                flexDirection: 'column',
                gap: '0.26rem',
                fontSize: '0.7rem',
                color: '#94a3b8',
                lineHeight: 1.4,
              }}
            >
              {card.bullets.map((b, bIdx) => (
                <li key={bIdx}>{b}</li>
              ))}
            </ul>
          </div>
        ))}
      </div>
    </div>
  );
}
