import React, { useState, useEffect, useMemo, useRef } from 'react';
import { 
  Zap, Activity, TrendingUp, TrendingDown, RefreshCw, Search, 
  Filter, Shield, Flame, Layers, ExternalLink, BarChart2, X,
  Calendar, CheckCircle, AlertTriangle, ChevronLeft, ChevronRight, Globe,
  Crosshair, Compass, ArrowUpRight, Award, Target, HelpCircle, Check,
  ShieldAlert, PieChart, Waves
} from 'lucide-react';
import './OptionsIntelligenceScreener.css';
import OptionsPnlSimulator from './OptionsPnlSimulator';
import SpyQqqPositioningWidget from './SpyQqqPositioningWidget';

// Lightweight pure SVG Sparkline
const Sparkline = ({ data = [], color = '#38bdf8', width = 100, height = 28 }) => {
  if (!data || data.length < 2) return <div style={{ width, height, background: 'rgba(255,255,255,0.03)', borderRadius: 4 }} />;
  
  const min = Math.min(...data);
  const max = Math.max(...data);
  const range = max - min || 1;
  
  const points = data.map((d, i) => {
    const x = (i / (data.length - 1)) * width;
    const y = height - 4 - ((d - min) / range) * (height - 8);
    return `${x.toFixed(1)},${y.toFixed(1)}`;
  }).join(' ');

  return (
    <svg className="sparkline-svg" width={width} height={height}>
      <polyline
        fill="none"
        stroke={color}
        strokeWidth="1.8"
        strokeLinecap="round"
        strokeLinejoin="round"
        points={points}
      />
    </svg>
  );
};

// Compact number formatter (K, M, B)
const formatKMB = (num) => {
  if (num === null || num === undefined || isNaN(num)) return '0';
  const abs = Math.abs(num);
  if (abs >= 1e9) return (num / 1e9).toFixed(2) + 'B';
  if (abs >= 1e6) return (num / 1e6).toFixed(2) + 'M';
  if (abs >= 1e3) return (num / 1e3).toFixed(1) + 'K';
  return Math.round(num).toLocaleString();
};

// Properly placed negative sign currency formatters (always -$X.XX, never $-X.XX)
const formatSignedDollar = (num, suffix = '', decimals = 2, showPlus = false) => {
  if (num === null || num === undefined || isNaN(Number(num))) return `$0${suffix}`;
  const n = Number(num);
  const absStr = Math.abs(n).toFixed(decimals);
  if (n < 0) return `-$${absStr}${suffix}`;
  if (n > 0 && showPlus) return `+$${absStr}${suffix}`;
  return `$${absStr}${suffix}`;
};

const formatSignedCompact = (num, showPlus = true) => {
  if (num === null || num === undefined || isNaN(Number(num))) return '$0';
  const n = Number(num);
  const absStr = formatKMB(Math.abs(n));
  if (n < 0) return `-$${absStr}`;
  if (n > 0 && showPlus) return `+$${absStr}`;
  return `$${absStr}`;
};

const OPTIONS_SCREENER_GUIDE = {
  presets: [
    {
      id: 'HIGHEST_FLOW_IMPACT',
      badge: '⚡ Highest Flow Impact',
      color: '#f59e0b',
      priority: 'Tier 1 · Market-Moving Notional Clout',
      formula: 'Flow Impact Score ≥ 50.0  OR  Impact Level ∈ {HIGH (≥55), EXTREME (≥70)}',
      subFormula: 'Score (0–100) = Notional Clout (0–40 pts) + Delta Imbalance (0–30 pts) + 20D Vol Surge (0–15 pts) + Whale/OI Shock (0–15 pts)',
      meaning: 'Isolates equities where today’s options dollar volume and directional delta imbalance are large enough to force market makers into aggressive underlying share hedging.',
      dealerMechanics: 'When institutional traders sweep one-sided contracts in size, dealers take the opposite side and must immediately buy or sell underlying shares to stay delta-neutral—turning options flow into the primary driver of cash-equity price action.',
      playbook: 'Click into the stock’s Deep Analytics modal to verify whether Net GEX is positive (orderly trend / pin support) or negative ( explosive gamma squeeze / cascade acceleration). Trade in the direction of Net Delta Flow ($ Net Δ).'
    },
    {
      id: 'CLEAN_BULLISH_SETUPS',
      badge: '🎯 Clean Bullish Setups',
      color: '#10b981',
      priority: 'Tier 1 · Stage 2 Technical + Options Confluence',
      formula: 'Stage 2 Uptrend (Close > SMA50 > SMA200)  AND  Within 15% of 60D High  AND  Close ≥ 0.98 × SMA20  AND  Call Vol ≥ 60%  AND  Total Vol ≥ 300',
      subFormula: 'Combines Weinstein Stage 2 structural trend & tight base proximity with ≥ 60% bullish call volume dominance.',
      meaning: 'Filters out noisy speculative call buying in broken downtrends and surfaces only structurally sound Stage 2 leaders holding near their 20-day moving average with aggressive institutional call accumulation.',
      dealerMechanics: 'Because price is already above rising 20/50/200 SMAs and within 15% of 60-day highs, overhead equity supply is thin. Dealer long-delta hedging on call buying directly fuels breakout continuation toward the Call Wall.',
      playbook: 'Highest-probability swing setup in the screener. Look for Bull Call Vertical Debit Spreads, OTM Call Calendar/Diagonal Spreads, or outright breakout equity shares targeting the primary Call Wall.'
    },
    {
      id: 'BOTTOM_FISHER',
      badge: '🎣 Sector Bottom-Fisher',
      color: '#38bdf8',
      priority: 'Tier 1 · Institutional Turnaround Accumulation + 1–3W Stage-2 Tracker',
      formula: 'Not Stage 2  AND  52W Drawdown ≥ 25%  AND  (Close ≥ 0.98 × SMA20 OR 5D Return ≥ +3.0%)  AND  (Call Vol ≥ 55% OR Vol PCR ≤ 0.85)  AND  Vol ≥ 150',
      subFormula: 'Includes 1–3 Week Post-Signal Cohort Tracker grading every signal into: 🚀 Stage 2 Graduated (>50 & 200 SMA), 🟢 Stage 2A (>50-SMA), 📈 Stage 1B (>20-SMA), ⏳ Base Retest, or ❌ Failed (Stage 4).',
      meaning: 'Detects beaten-down stocks transitioning out of Stage 4 capitulation into Stage 1/2 turnaround bases where smart-money call buyers step in—and tracks their subsequent 1W (+5D), 2W (+10D), and 3W (+15D) price & stage progression.',
      dealerMechanics: 'Beaten-down equities carry heavy downside put open interest. As price stabilizes above the 20-SMA and call flow enters, decaying put vanna/charm forces dealers to buy back short-stock hedges, fueling rallies toward the 50-SMA and 200-SMA.',
      playbook: 'Use the 1–3 Week Post-Signal Tracker to focus on stocks that hold above their 20-SMA and clear their 50-SMA (Stage 2A / Stage 2 Graduation) with expanding Call OI since signal, while immediately cutting ❌ Failed Breakdowns that undercut their pre-signal 10D pivot low.'
    },
    {
      id: 'OPTIONS_TAILWIND',
      badge: '🚀 Options Tailwind',
      color: '#00E676',
      priority: 'Tier 1 · Intraday & Multi-Day Dealer Momentum',
      formula: 'Call Vol % ≥ 60%  AND  Unusual Vol Ratio ≥ 1.20x (vs 20D Avg)  AND  (Net GEX ≥ 0 OR |Spot − Max Pain| < $10)',
      subFormula: 'High-velocity call dominance (≥ 1.5:1 Call/Put ratio) paired with ≥ +20% volume expansion and supportive dealer gamma.',
      meaning: 'Identifies stocks experiencing an active options-driven tailwind where surging call volume and supportive gamma structure align to push underlying price higher.',
      dealerMechanics: 'Dealers are net short calls on the session’s flow while Net GEX is non-negative (preventing a downside negative-gamma trap). As spot ticks higher, rising call delta forces continuous dealer share buying into the close.',
      playbook: 'Ideal for intraday momentum and 3–10 day directional swings. Confirm that spot is holding above the Zero Gamma Flip level and aim for the nearest upside Call Wall strike.'
    },
    {
      id: 'VOL_SQUEEZE',
      badge: '💥 Vol Squeeze / Expansion',
      color: '#a855f7',
      priority: 'Tier 1 · Implied Volatility Breakout Regime',
      formula: '30D IV Rank ≥ 75%  AND  5-Day ATM IV Change > 0  AND  Total Options Vol ≥ 50',
      subFormula: 'IV Rank = (Current 30D ATM IV − 30D Min IV) / (30D Max IV − 30D Min IV) × 100 ≥ 75%',
      meaning: 'Flags equities where implied volatility is actively expanding into the top quartile (≥ 75th percentile) of its 30-day range—signaling an imminent catalyst, breakout squeeze, or institutional repricing of risk.',
      dealerMechanics: 'Rapidly rising ATM IV expands option vega and widens expected move bands. If paired with >60% Call Volume, dealers face a right-tail Vanna/Gamma squeeze; if paired with rich IV vs Realized HV, option premiums are ripe for structured spread harvesting.',
      playbook: 'Avoid buying expensive naked single-leg options at peak IV. Use defined-risk Vertical Credit Spreads, Iron Condors (if range-bound), or Ratio/Broken-Wing Butterflies to sell rich wing volatility.'
    },
    {
      id: 'WHALE_SWEEPS',
      badge: '🐋 Whale Sweeps',
      color: '#f59e0b',
      priority: 'Tier 1 · Institutional Block Urgency',
      formula: 'At least 1 Contract with Volume / Open Interest (Vol/OI) ≥ 2.0x  AND  Contract Volume ≥ 1,000 Contracts',
      subFormula: 'Single-strike volume is at least double the entire existing open interest at that strike with institutional block size (≥ 1,000 lots).',
      meaning: 'Captures urgent institutional sweep orders where a large fund is opening a brand-new position at a specific strike and expiration in a single session, demanding immediate execution across exchanges.',
      dealerMechanics: 'Because Volume exceeds 200% of prior Open Interest on a single strike, market makers absorb a concentrated gamma/delta shock at that exact strike price, turning it into an immediate magnetic pin or breakout trigger.',
      playbook: 'Inspect the "Top Unusual Sweep" column and Tab 6 (Unusual Sweeps) in the modal to see the exact strike, expiry, and Call/Put direction. Follow high-DTE OTM Call sweeps; fade or hedge sudden front-week Put sweeps.'
    },
    {
      id: 'CALL_ACCUMULATION',
      badge: '🚀 Call Accumulation',
      color: '#10b981',
      priority: 'Tier 2 · Multi-Day Institutional Positioning',
      formula: '5D Net Call OI Growth (ΔCall OI − ΔPut OI) > +500 Contracts  AND  Call Vol % ≥ 58%  AND  5D Total OI Growth > +0.5%',
      subFormula: 'Tracks sustained 5-day expansion in Call Open Interest outpacing Put Open Interest alongside daily call dominance.',
      meaning: 'Separates 1-day day-trading noise from genuine multi-session institutional position building. Rising Open Interest confirms that calls are being bought and held overnight rather than day-traded and closed.',
      dealerMechanics: 'Cumulative dealer short-call open interest builds up over 5+ sessions, creating a persistent upward Vanna and Charm tailwind as each day passes.',
      playbook: 'Strong swing-trading signal (2–6 week horizon). Pair with the 30D OI Sparkline in the table to confirm a steady staircase of rising open interest.'
    },
    {
      id: 'PUT_HEDGING',
      badge: '🛡️ Institutional Put Hedge',
      color: '#ef4444',
      priority: 'Tier 2 · Downside Tail Protection & Crash Skew',
      formula: '5D Put OI Change > 5D Call OI Change  AND  30D 25Δ Skew Rank ≥ 70%  AND  Volume Put/Call Ratio (PCR) ≥ 1.05',
      subFormula: '25Δ Skew = IV(25Δ Put) − IV(25Δ Call) in top 30% of its 30-day range while Put OI and Put Volume dominate.',
      meaning: 'Indicates that institutions are aggressively bidding up downside OTM puts for portfolio protection or positioning for a downside breakdown.',
      dealerMechanics: 'Two distinct outcomes depending on GEX: (1) If Net GEX < 0 (Negative Gamma), heavy put buying forces dealers to short stock into weakness (Bearish Put Cascade). (2) If Net GEX > 0 and spot holds the Put Wall, over-hedged puts decay and fuel a Vanna short-covering bounce.',
      playbook: 'If technical trend is broken (below 50-SMA & Zero Gamma), trade Bear Put Spreads. If stock is in a strong Stage 2 uptrend pulling back to support, sell Bull Put Credit Spreads below the Put Wall to harvest rich 25Δ put skew.'
    },
    {
      id: 'VOL_CRUSH',
      badge: '📉 Vol Crush / Decay',
      color: '#38bdf8',
      priority: 'Tier 3 · Cheap Convexity & Post-Event Compression',
      formula: '30D IV Rank ≤ 25%  AND  5-Day ATM IV Change < −1.0% (−0.01)',
      subFormula: 'Implied volatility has compressed into the bottom quartile (≤ 25th percentile) of its 30-day range.',
      meaning: 'Identifies stocks where implied volatility has been crushed to 30-day lows—either after an earnings/macro catalyst has passed or during a quiet Volatility Contraction Pattern (VCP) coil.',
      dealerMechanics: 'Option gamma and vega are priced at a steep discount. Market makers have minimal volatility buffer priced in, meaning any unexpected directional catalyst will spark a violent IV expansion.',
      playbook: 'Best environment for Long Volatility / Long Convexity strategies: Long ATM Straddles/Strangles, Long Call/Put Debit tickets, or Calendar Spreads before the next expansion cycle.'
    },
    {
      id: 'BULLISH_BIAS',
      badge: '📈 Call Dominance',
      color: '#06b6d4',
      priority: 'Tier 3 · Broad Bullish Order Flow',
      formula: 'Call Volume % ≥ 65% (Call/Put Ratio ≥ 1.85x)  AND  5-Day Total OI Change > 0%',
      subFormula: 'Nearly two-thirds or more of all options contracts traded today are Calls, accompanied by positive 5-day Open Interest growth.',
      meaning: 'Broad directional filter capturing stocks where nearly 2 out of every 3 options traded are calls and overall positioning is expanding.',
      dealerMechanics: 'Net positive delta flow from option buyers requires dealers to accumulate long underlying delta hedges across the session.',
      playbook: 'Use as a directional bias filter and combine with Sort by Flow Impact Score or Unusual Vol Ratio to find the highest-conviction momentum names.'
    },
    {
      id: 'EVENT_KINK',
      badge: '⚡ Event Kink Trap',
      color: '#f43f5e',
      priority: 'Tier 1 · Event Volatility Guardrail (OOS Backtest)',
      formula: '(ATM IV / 20D Prior Median ≥ 1.25x & 5D IV Δ ≥ +5pt) OR (IV Ratio ≥ 1.35x) OR (Earnings ≤ 14d & Raw VRP ≥ +8) with Forward-Variance Kink',
      subFormula: 'Separates localized catalyst variance V_event = (σ₁² − σ_fwd²)·T₁ from clean diffusive volatility σ_fwd.',
      meaning: 'Identifies stocks pricing an acute discrete event kink in front-month options. Walk-Forward OOS backtest (n=1,716) proves Event Kink setups averaged -37.6% 5D IV crush (75.1% suffered ≥8pt drop; 91.0% IV > FwdRV5).',
      dealerMechanics: 'Near-term event variance dominates the option premium. The moment the binary catalyst clears, implied volatility collapses toward clean diffusive σ_fwd—crushing naked long calls and puts even on small favorable moves.',
      playbook: 'NEVER buy naive naked calls or puts into peak front IV. Switch to Event-Aware Bull/Bear Diagonals & Calendars (short front-peak IV / long post-event back month), Event-Width Iron Condors (> ±Implied Jump), or wait for Post-Crush Reset.'
    },
    {
      id: 'CLEAN_RICH_VRP',
      badge: '💰 Clean Rich VRP',
      color: '#f59e0b',
      priority: 'Tier 1 · Diffusive Credit Edge (Event-Stripped)',
      formula: 'NO Event Kink  AND  Clean VRP (Clean IV30 − Trailing 20D Realized HV20) ≥ +8.0 pts',
      subFormula: 'Strips out binary event kinks so only steady diffusive Variance Risk Premium candidates surface.',
      meaning: 'Walk-Forward OOS backtest (n=12,591) shows Clean Rich VRP options overpriced subsequent 5D realized volatility 84.6% of the time with 81.2% finishing inside ±1σ.',
      dealerMechanics: 'Absence of a front-month event kink removes sudden binary crush discontinuities while elevated diffusive IV lets theta and vega decay steadily into expiration.',
      playbook: 'Prime universe for Bull Put Credit Spreads (below Put Wall on Stage 2 pullbacks), Bear Call Credit Spreads (in Stage 3/4), or Iron Condors in positive GEX regimes.'
    },
    {
      id: 'CLEAN_CHEAP_VRP',
      badge: '🎯 Clean Cheap VRP',
      color: '#10b981',
      priority: 'Tier 1 · Diffusive Long Convexity Edge',
      formula: 'NO Event Kink  AND  Clean VRP (Clean IV30 − Trailing 20D Realized HV20) ≤ −4.0 pts',
      subFormula: 'Options trade below recent 20-day realized volatility without event-crush distortion.',
      meaning: 'Walk-Forward OOS backtest (n=11,817) shows Clean Cheap VRP underpriced subsequent 5D realized volatility 63.5% of the time (only 36.5% IV > RV5) with +7.4% average 5D IV expansion.',
      dealerMechanics: 'When options underprice actual daily share movement and no imminent event kink exists, long-gamma buyers earn positive gamma scalping and vega tailwind.',
      playbook: 'Ideal environment for directional Bull Call / Bear Put Debit Spreads, Calendars, and Diagonals aligned with Stage & Net Delta Flow.'
    },
    {
      id: 'POST_CRUSH_RESET',
      badge: '🔄 Post-Crush Reset',
      color: '#38bdf8',
      priority: 'Tier 2 · Post-Catalyst IV Compression Re-Entry',
      formula: 'NO Active Event Kink  AND  5D ATM IV Δ ≤ −10.0 pts  AND  Raw VRP < +6.0 pts',
      subFormula: 'Captures stocks immediately after an event volatility crush has washed out excess option premium.',
      meaning: 'Walk-Forward OOS backtest (n=3,765) shows Post-Crush resets rebounded +16.2% in 5D ATM IV on average with 53.7% breaking outside ±1σ (and only 37.1% IV > FwdRV5).',
      dealerMechanics: 'Post-event liquidation drops front implied vol faster than institutional hedging needs normalize, leaving post-catalyst continuation moves underpriced.',
      playbook: 'Deploy directional Debit Spreads or long convexity verticals to capture post-earnings announcement drift (PEAD) after the front-week vega tax has already been paid.'
    },
    {
      id: 'VANNA_RALLY',
      badge: '🔥 Vanna-Fueled Rally',
      color: '#10b981',
      priority: 'Tier 1 · Calibrated Vanna Tailwind Scanner (OOS-Verified)',
      formula: 'Fuel ≥ 62%  AND  Score ≥ 62%  AND  NO Event Kink  AND  IV ≤ 95%  AND  Net GEX ≥ 0  AND  (5D Ret ≥ 1.5% or >20SMA)',
      subFormula: '4-Pillar Vanna Fuel Remaining = 35% 25Δ Put Skew + 30% Clean VRP/IV + 20% Dealer GEX + 15% Put OI Retention − Stress Penalty.',
      meaning: 'Identifies equities actively rallying with deep dealer put-skew & diffusive VRP cushion still left in the tank. Locked OOS Walk-Forward (n=145) delivered +1.53% 5D alpha vs SPY (55.2% beat-SPY, -4.09% 5D MDD vs -6.86% baseline).',
      dealerMechanics: 'Customers hold downside put hedges with elevated skew & diffusive IV. As price stabilizes and IV decays, positive put vanna shrinks put delta exponentially—forcing market makers to unwind short-stock hedges into the rally.',
      playbook: 'Press long equity / call debit spreads while Vanna Fuel Remaining ≥ 62%. Flag false positives or confirm winners directly on any row to feed the next calibration loop.'
    },
    {
      id: 'VANNA_EXHAUSTED',
      badge: '⛽ Vanna Tank Empty',
      color: '#f43f5e',
      priority: 'Risk Guard · Long Profit-Booking & Exhaustion Warning',
      formula: '5D Ret ≥ +1.5%  AND  Vanna Fuel Remaining < 28% (Put Skew & VRP Cushion Depleted)',
      subFormula: 'Flags extended 5D rallies where put-hedge skew and diffusive IV cushion have already completely washed out.',
      meaning: 'Once put skew flattens and VRP cushion drops below 28%, dealer short-covering vanna tailwinds disappear. Walk-forward Train (-3.52% alpha) & OOS (-0.28% alpha, -7.24% MDD) confirm elevated pullback risk.',
      dealerMechanics: 'With customer puts liquidated and IV compressed to 15-day floors, dealers have no more short delta hedges left to buy back—leaving rallies vulnerable to sharp air-pockets.',
      playbook: 'Avoid chasing fresh longs. Tighten trailing stops, book partial gains, or roll naked calls into collar/spread protection.'
    },
    {
      id: 'PUT_WALL_DEFENSE',
      badge: '🧱 Put Wall Defense',
      color: '#10b981',
      priority: 'Phase 1 · Dealer Structural Floor',
      formula: 'Put Wall within [-1.5%, +3.5%] below Spot AND Net GEX ≥ 0 AND Call Vol ≥ 52%',
      subFormula: 'Spot pulls back onto the largest dealer Put Gamma Wall in a positive-gamma regime.',
      meaning: 'Market makers are long puts at the Put Wall, turning that strike into an institutional buy zone where dealer short-hedges unwind into dips.',
      dealerMechanics: 'Above the Put Wall in Net GEX ≥ 0, dealers buy dips and sell rips, compressing downside variance and defending the floor.',
      playbook: 'Sell Bull Put Credit Spreads anchored below the Put Wall or deploy Bull Call Debit spreads targeting the Call Wall.'
    },
    {
      id: 'CALL_WALL_SQUEEZE',
      badge: '🚀 Call Wall Squeeze',
      color: '#f59e0b',
      priority: 'Phase 1 · Breakout Pin Test',
      formula: 'Call Wall within [-2.0%, +3.5%] of Spot AND Call Vol ≥ 58% AND 5D Net Call OI > 0',
      subFormula: 'Price presses or breaches the top Call Gamma Wall with fresh overnight Call Open Interest expansion.',
      meaning: 'Heavy OTM call accumulation forces dealers to lift Call Wall ceiling hedges when spot accelerates through the pin.',
      dealerMechanics: 'Positive 5D Call OI proves buyers are rolling higher rather than taking profits into resistance.',
      playbook: 'Trade Call Debit Spreads or diagonal breakouts only on confirmed volume clearance above the Call Wall.'
    },
    {
      id: 'GAMMA_UNCLENCH',
      badge: '📅 OpEx Gamma Unclench',
      color: '#a855f7',
      priority: 'Phase 1 · Expiration Volatility Release',
      formula: 'OpEx Gamma Share ≤ 7 DTE ≥ 35% AND |Net GEX| ≥ $0.5M',
      subFormula: 'More than a third of all dealer gamma sits in the expiring front cycle.',
      meaning: 'Once front-cycle gamma rolls off, the invisible hedging brake vanishes and trend moves accelerate sharply.',
      dealerMechanics: 'High concentration of expiring OI pins price temporarily into Friday OpEx, followed by post-OpEx range expansion.',
      playbook: 'Use post-OpEx dated expirations (25–45 DTE) to capture directional release once front gamma clears.'
    },
    {
      id: 'TERM_BACKWARDATION',
      badge: '📐 Term Backwardation',
      color: '#38bdf8',
      priority: 'Phase 1 · IV30 / IV90 Calendar Arb',
      formula: 'Term Structure Slope (30D ATM IV / 90D ATM IV) ≥ 1.15x',
      subFormula: 'Front-month implied volatility trades at ≥ +15% premium over 90-day back-month IV.',
      meaning: 'Markets are pricing steep short-term event risk relative to longer-dated equilibrium volatility.',
      dealerMechanics: 'Front-month vega decays faster than back-month vega once near-term catalysts pass.',
      playbook: 'Deploy Bull/Bear Calendar or Diagonal Spreads (short rich front month, long calmer 60–90 DTE back month).'
    },
    {
      id: 'WHALE_STICKY',
      badge: '🐋 Sticky Whales (T+1)',
      color: '#fbbf24',
      priority: 'Phase 1 · T+1 OI Stickiness Proof',
      formula: 'T−1 Sweep OI Retention ≥ 65% (CONFIRMED_OPEN) OR Repeat Call Sweeps ≥ 2 of Last 5 Days',
      subFormula: 'Cross-references yesterday’s unusual sweeps against today’s actual Open Interest delta.',
      meaning: 'Separates real institutional opening accumulation from intraday closing/scalping volume.',
      dealerMechanics: 'When block sweeps remain in Open Interest overnight, dealers carry persistent directional exposure.',
      playbook: 'Prioritize CONFIRMED_OPEN and 2–5D Repeat Sweep names aligned with Stage 2 or Super Confluence.'
    },
    {
      id: 'SUPER_CONFLUENCE',
      badge: '🔗 Super Confluence (2+)',
      color: '#34d399',
      priority: 'Phase 1 · Multi-Engine Institutional Convergence',
      formula: '≥ 2 Non-Options Engines Aligned (Market Profile / Wyckoff / Candlestick / Gann / DeepVue RS) + Flow Impact ≥ 35',
      subFormula: 'Fuses Options Flow with AMT Value Area, Wyckoff Phase, 90-Pattern Candlesticks, Gann 1x1 & RS.',
      meaning: 'Highest-conviction institutional setups where price structure, volume profile, and dealer flow agree.',
      dealerMechanics: 'Technical breakout buyers and dealer delta-hedgers act in the exact same direction simultaneously.',
      playbook: 'Open Deep Terminal → P&L & IV Simulator to size defined-risk spreads aligned with the structural pivot.'
    },
    {
      id: 'LIQUID_TICKET',
      badge: '🎫 Executable Tickets (A/B)',
      color: '#06b6d4',
      priority: 'Phase 2 · Tight Bid-Ask Liquidity Filter',
      formula: 'Live Chain Spread Computed AND Bid-Ask Spread ≤ 10% AND Min Leg OI ≥ 50 (Grade A/B)',
      subFormula: 'Automatically grades spreads from Grade A (≤5% spread, ≥200 OI) to ILLIQUID.',
      meaning: 'Prevents slippage traps by surfacing only tight, institutional-grade executable multi-leg tickets.',
      dealerMechanics: 'Tighter spreads indicate active two-sided dealer quoting and lower round-trip friction.',
      playbook: 'Inspect exact strikes, DTE, POP%, EV, and run stress scenarios in the 🎛️ P&L & IV Simulator tab.'
    }
  ],
  metrics: [
    {
      name: '⚡ Flow Impact Score (0–100) & Level',
      formula: 'Score = Notional (0–40) + Delta Imbalance (0–30) + Vol Surge (0–15) + Whale/OI Shock (0–15)',
      thresholds: '🚨 EXTREME: ≥ 70  |  ⚡ HIGH: 55–69.9  |  🌊 MODERATE: 40–54.9  |  NORMAL: < 40',
      desc: 'Our flagship institutional composite score measuring how much pressure today’s options activity exerts on the underlying stock price. Weighs total dollar notional clout (log-scaled from $100K to $100B), one-sided call/put imbalance, volume vs. 20-day average, and block sweep anomalies.'
    },
    {
      name: '💰 Notional Flow ($) & 🎯 Net Delta Flow ($ Net Δ)',
      formula: 'Notional = Total Vol × Spot × 100   |   Net Δ Flow = (Call Vol − Put Vol) × Spot × 100',
      thresholds: 'Green (+$ Net Δ) = Net Call Delta Demand  |  Red (−$ Net Δ) = Net Put Delta Demand',
      desc: 'Converts raw contract counts into actual institutional dollar exposure. A 10,000-contract print on a $500 stock ($500M notional) exerts 100x more dealer hedging pressure than 10,000 contracts on a $5 stock ($5M notional).'
    },
    {
      name: '📊 30D OI Trend Sparkline & 5D Δ %',
      formula: '5D OI Δ % = ((Current Total OI − Total OI 5 Days Ago) / Total OI 5 Days Ago) × 100',
      thresholds: 'Emerald (+%) = Institutional Position Building  |  Red (−%) = Position Closing / Expiration Roll-Off',
      desc: 'Volume shows today’s activity, but Open Interest (OI) shows positions held overnight. A rising 30-day OI sparkline with positive 5D Δ% confirms smart money is accumulating and holding exposure.'
    },
    {
      name: '🔥 Unusual Vol Ratio (x Avg)',
      formula: 'Vol Ratio = Today Total Options Volume / max(20-Day Average Options Volume, 100)',
      thresholds: '🔥 Hot (Red): ≥ 2.0x Avg  |  ⚡ Elevated (Amber): 1.3x–1.99x Avg  |  Normal: < 1.3x Avg',
      desc: 'Measures how abnormal today’s options volume is relative to the stock’s own 20-day baseline. A 3.0x Vol Ratio means options trading is running at 300% of normal daily pace.'
    },
    {
      name: '⚖️ Call / Put Flow Split (% C / % P)',
      formula: 'Call % = (Total Call Vol / Total Vol) × 100   |   Put % = 100% − Call %',
      thresholds: 'Bullish Dominance: ≥ 60% Calls  |  Balanced: 45%–59% Calls  |  Bearish / Hedging: ≥ 55% Puts',
      desc: 'Visual horizontal tug-of-war bar showing the exact percentage breakdown between Call volume (emerald) and Put volume (red), plus the Order Flow Imbalance multiplier (e.g., 2.4x C).'
    },
    {
      name: '📈 30D IV Rank (%) & ATM IV (%)',
      formula: 'IV Rank = (Current 30D ATM IV − 30D Min IV) / (30D Max IV − 30D Min IV) × 100',
      thresholds: 'Purple (>70%): Expensive Vol (Sell Credit/Spreads)  |  Cyan (<30%): Cheap Vol (Buy Debit/Convexity)',
      desc: 'ATM IV shows the absolute annualized volatility priced into 30-day at-the-money options, while 30D IV Rank contextualizes whether that IV is high or low relative to the stock’s own past 30 trading days.'
    },
    {
      name: '🛡️ 30D Skew Rank (25-Delta Put vs. Call)',
      formula: 'Skew_25Δ = IV(25Δ OTM Put) − IV(25Δ OTM Call)   |   Skew Rank = 30D Percentile of Skew_25Δ',
      thresholds: 'Red (≥ 70%): Steep Crash Protection Fear  |  Neutral (30%–69%)  |  Green (< 30%): Call Wing Bid / Low Put Fear',
      desc: 'Measures the relative richness of downside 25-delta puts versus upside 25-delta calls over the last 30 days. High Skew Rank (>70%) indicates institutions are paying a steep premium for downside tail insurance.'
    },
    {
      name: '🐋 Top Unusual Sweep & Est. Premium',
      formula: 'Flags individual option contracts where Contract Volume / Open Interest (Vol/OI) ≥ 1.4x',
      thresholds: 'Whale Sweep Qualification: Vol/OI ≥ 2.0x AND Volume ≥ 1,000 contracts',
      desc: 'Pinpoints the single most anomalous individual option contract (Strike, Expiration, Call/Put, Vol/OI multiple, and Estimated Dollar Premium) driving today’s unusual flow.'
    },
    {
      name: '💧 Activity & Liquidity Tier Filter',
      formula: 'All Activity (Any Vol)  |  Active Flow (Total Vol ≥ 100)  |  High Liquidity (Total Vol ≥ 1,000)',
      thresholds: 'Use "High Liquidity (Vol ≥ 1,000)" for tight bid-ask spreads; use "All Activity" to uncover early small-cap stealth positioning.',
      desc: 'Allows you to filter the 5,700+ stock universe by daily contract liquidity so you can focus either on institutional mega/large-cap chains or scan the entire US optionable market.'
    },
    {
      name: '⚡ Event Kink, Clean VRP & Implied Event Jump',
      formula: 'Clean σ_fwd = sqrt((σ₂²·T₂ − σ₁²·T₁)/(T₂ − T₁))  |  Event Move (1σ) = sqrt((σ₁² − σ_fwd²)·T₁)  |  Clean VRP = Clean IV − HV20',
      thresholds: '⚡ KINK: Peak − Clean Forward IV ≥ 4pt (avoid naked debits)  |  💰 CLEAN RICH: Clean VRP ≥ +8pt  |  🎯 CLEAN CHEAP: Clean VRP ≤ −4pt',
      desc: 'Decomposes total implied volatility into Clean Diffusive Volatility and Discrete Event Kink Variance validated on 63,867 Walk-Forward Train/OOS ticker-days.'
    },
    {
      name: '🧭 GEX × DEX Regime Matrix (e.g. +GEX + Short Delta)',
      formula: 'Quadrant = sign(Net GEX) × sign(Net DEX)   |   Gamma ≈ Curvature near ATM/Short-DTE   |   Delta ≈ Directional Inventory (All Strikes/DTEs)',
      thresholds: '+GEX / Short Δ: Capped Mean-Reversion (dips cushioned above Zero Gamma; rallies heavy until puts unwind)  |  +GEX / Long Δ: Calm Bull Grind  |  -GEX / Short Δ: Cascade Trap  |  -GEX / Long Δ: Whippy Squeeze',
      desc: '+GEX and Short Delta frequently coexist when ATM/short-DTE calls dominate Gamma (+GEX) while ITM/longer-DTE put OI (or dealer long-put flow from put selling) keeps Net Delta negative (-DEX).'
    }
  ],
  vectors: [
    {
      badge: '🚀 Call Gamma Squeeze Vector',
      color: '#10b981',
      trigger: 'Call Vol ≥ 65% + Flow Impact ≥ 45 + Non-Cascade Dealer Gamma (or Squeeze Score ≥ 60)',
      explanation: 'Aggressive call buying is hitting an options chain where dealers are forced to buy underlying stock as price rises. Creates self-reinforcing upward momentum toward the Call Wall.'
    },
    {
      badge: '⚠️ Call Flow vs Bearish Cascade',
      color: '#f59e0b',
      trigger: 'Call Vol ≥ 65% + Flow Impact ≥ 45 + Negative Dealer Gamma Cascade (Cascade Risk ≥ 65 or Net GEX ≤ −$0.2M)',
      explanation: 'Warning signal: Retail/speculative traders are buying calls, but the stock is trapped in a Negative Gamma Cascade below Zero Gamma. Dealer short-gamma selling into weakness overwhelms call delta unless Zero Gamma is reclaimed.'
    },
    {
      badge: '🛡️ Put Delta Cascade Vector',
      color: '#ef4444',
      trigger: 'Put Vol ≥ 65% (Call Vol ≤ 35%) + Flow Impact ≥ 45 + Negative Dealer Gamma',
      explanation: 'High-alert bearish regime: Heavy put buying is compounding negative dealer gamma, forcing market makers to short underlying shares as spot falls—accelerating downside liquidation.'
    },
    {
      badge: '🛡️ Institutional Put Hedge (Buffered)',
      color: '#38bdf8',
      trigger: 'Put Vol ≥ 65% + Flow Impact ≥ 45 + Positive Dealer Gamma (Net GEX > 0)',
      explanation: 'Institutions are buying downside put insurance, but positive dealer gamma acts as a structural shock absorber. If spot holds the Put Wall, decaying put hedges often trigger a Vanna bounce.'
    },
    {
      badge: '🌪️ Negative Gamma Cascade Vector',
      color: '#f43f5e',
      trigger: 'Cascade Score ≥ 65 (or Net GEX ≤ −$0.2M) + Flow Impact ≥ 45',
      explanation: 'Dealers are net short gamma below the Zero Gamma flip level, meaning they must sell as price drops and buy as price rises—amplifying intraday volatility and downside air-pockets.'
    },
    {
      badge: '🏛️ Mega-Cap Notional Anchor',
      color: '#c084fc',
      trigger: 'Daily Options Notional Volume ≥ $5.0 Billion',
      explanation: 'Index/Mega-cap liquidity anchor (e.g., NVDA, TSLA, AAPL, SPY, QQQ) where multi-billion-dollar options gamma and delta flows dictate broader sector and index rebalancing.'
    }
  ],
  liveFlow: [
    {
      id: 'unusual',
      badge: '🔥 Top 10 Unusual Calls',
      color: '#34d399',
      formula: 'Calls today (since 9:30 AM ET) · ASK_SIDE / ABOVE_MID · Tier 1: Vol ≥ 150, Prem ≥ $50K, Vol/OI ≥ 1.25× (or Vol ≥ 300, Prem ≥ $150K, Vol/OI ≥ 0.65×) · Call Share ≥ 55%',
      meaning: 'Highlights aggressive, fresh institutional call buying printing on the offer with volume surging relative to open interest.',
      badges: 'STRIKE LADDER (rolling up strikes) · RELOADING xN (repeat intraday waves) · AT WHALE COST (spot near first-spotted entry) · Opt P&L% vs contract VWAP',
      playbook: 'Prioritize Tier-1 ASK_SIDE names at AT WHALE COST or CONFIRMING (+1.2% to +3.5%) with positive stock drift and high call share; avoid chasing EXTENDED (> +3.5%) entries.'
    },
    {
      id: 'gamma',
      badge: '⚡ Top 10 Gamma Squeezes',
      color: '#c084fc',
      formula: '0–14 DTE Call Vol ≥ 300, Prem ≥ $35K, Call Share ≥ 60%, Day% ≥ -0.75% · Within −4.5% to +3.5% of Call Wall (or Neg-GEX + Day% ≥ +1.2% + $75K prem)',
      meaning: 'Spots short-dated call buying hammering or breaking the Call Wall where dealers must buy shares to stay delta-hedged.',
      badges: 'WALL ROLL ($old→$new Call Wall shifting higher) · CALL WALL BREAK · HAMMERING WALL · NEG-GEX IGNITION · WAVES xN',
      playbook: 'Highest conviction occurs on CALL WALL BREAK or WALL ROLL with repeat waves (x2+) and green Opt P&L% vs session VWAP; manage tightly if spot pulls back under the wall.'
    },
    {
      id: 'bearish_puts',
      badge: '🩸 Top 10 Bearish Puts',
      color: '#fb7185',
      formula: 'Puts today · ASK_SIDE / ABOVE_MID · Strike 65%–105% of spot · Tier 1 Vol/Prem/Vol-OI floors · Ticker Put Share ≥ 45%',
      meaning: 'Mirror of Unusual Calls — surfaces aggressive downside put sweeps, hedging surges, and breakdowns below dealer Put Walls.',
      badges: 'PUT WALL BREAK (spot ≤ Put Wall) · NEG-GEX CRASH (short-gamma air-pocket) · PUT SWEEP · Live PW distance & Opt P&L%',
      playbook: 'Watch PUT WALL BREAK + NEG-GEX CRASH for downside continuation or hedge timing; treat isolated sweeps on strong green tickers above Put Wall cautiously as insurance.'
    },
    {
      id: 'put_sellers',
      badge: '🏦 Top 10 Put Sellers',
      color: '#22d3ee',
      formula: 'Strict BID_SIDE Puts (0–65 DTE, 72%–102% of spot) · Vol ≥ 75 & Prem ≥ $25K (early-bell scaled 9:30–10:00 AM ET)',
      meaning: 'Identifies smart-money institutions selling OTM puts on the bid to collect premium and establish a structural price floor.',
      badges: 'DIP FLOOR BUILDER (selling puts on red days) · DEFENDING PUT WALL (within 3% of Put Wall) · BULLISH PUT WRITE · Breakeven (BE) & Cushion%',
      playbook: 'Use the written strike and breakeven (Strike − VWAP) as institutional support zones for bullish pullbacks or bull put credit spreads.'
    },
    {
      id: 'stealth',
      badge: '🤫 Top 10 Stealth Flow',
      color: '#fbbf24',
      formula: 'Flat Price (|Day%| ≤ 1.25%) · ASK_SIDE / ABOVE_MID Sweeps · Vol ≥ 100, Prem ≥ $35K, Vol/OI ≥ 0.75× (or Pace ≥ 1.75×) · Aligned ticker flow (≥ 58% C or ≥ 55% P)',
      meaning: 'Catches quiet whale accumulation or distribution while the underlying stock is still flat — before the breakout or breakdown hits scanners.',
      badges: 'FLAT COIL (|Day%| ≤ 0.5%) · STEALTH LOAD · BULLISH / BEARISH direction tag · WAVES xN',
      playbook: 'Add to live intraday watchlists and wait for a range break (PMH/ORB/VWAP) in the direction of the hidden sweep to enter before chasing extended moves.'
    },
    {
      id: 'iv_surge',
      badge: '💣 Top 10 IV Surge',
      color: '#fb923c',
      formula: 'Live 30D ATM IV vs prior-session baseline: ≥ +3.0 IV pts AND ≥ +8.0% relative jump · Volume ≥ 400 contracts (early-bell scaled)',
      meaning: 'Detects sudden intraday implied volatility bidding — often signaling unannounced news, M&A rumors, FDA/trial leaks, or approaching binary events.',
      badges: 'RUMOR / EVENT POP (≥ +20% rel while spot calm) · VOL EXPANSION (≥ +15% rel) · INVERTED TERM (30D IV > 90D IV × 1.03)',
      playbook: 'Respect binary risk: avoid naked short premium on INVERTED TERM spikes, size smaller on directional trades, and check news/catalyst feeds immediately.'
    },
    {
      id: 'flip_pins',
      badge: '🧲 Top 10 Flip & Pins',
      color: '#60a5fa',
      formula: 'Gamma Flip Cross (prior spot & live spot straddling GF, or |spot−GF| ≤ 0.75%) · OR Pin Magnet (Net GEX > 0, within 0.65% of Call Wall / Put Wall / Max Pain)',
      meaning: 'Tracks stocks crossing the dealer hedging regime boundary (dampening ↔ accelerating) or magnetically pinned near major OpEx strikes.',
      badges: 'FLIPPED NEG-GEX (vol expansion risk) · FLIPPED LONG-GEX (stabilizing) · TESTING GAMMA FLIP · CALL WALL PIN · PUT WALL PIN · MAX PAIN PIN',
      playbook: 'On FLIPPED NEG-GEX expect wider intraday swings and failed mean-reversion; on OpEx PINS expect choppy range-bound action favorable for defined-risk iron condors/butterflies.'
    },
    {
      id: 'call_writers',
      badge: '⚠️ Top 10 Call Writers',
      color: '#f472b6',
      formula: 'Strict BID_SIDE Calls (0–65 DTE, 98%–130% of spot) · Vol ≥ 75 & Prem ≥ $25K (early-bell scaled 9:30–10:00 AM ET)',
      meaning: 'Reveals institutions selling OTM calls on the bid into strength or at the Call Wall — signaling upside resistance and call overwriting.',
      badges: 'CAPPING AT WALL (within 3% of Call Wall) · SELLING INTO RALLY (green day ≥ +0.5%) · CALL OVERWRITE',
      playbook: 'Use as a take-profit / trim signal on extended longs or avoid chasing breakouts straight into heavy institutional call supply.'
    },
    {
      id: 'sector_flow',
      badge: '🌊 Sector Flow & Divergences',
      color: '#2dd4bf',
      formula: 'Rolls up live call $ vs put $ premium across all 250 chains by GICS sector · Divergences: Red ≤ −0.75% w/ ≥ 68% C ($120K+) or Green ≥ +0.75% w/ ≥ 60% P ($120K+)',
      meaning: 'Shows real-time institutional sector rotation (net call minus put dollars) and spots single-stock price-vs-flow disagreements.',
      badges: 'KPI Strip (Total Call $, Put $, Net Market $) · Diverging Green/Red Sector Bars + Top Leader · RED STOCK / WHALE CALLS · GREEN STOCK / WHALE PUTS',
      playbook: 'Favor longs inside net-positive sectors with high bull/bear ticker breadth and monitor RED STOCK / WHALE CALLS for reversal bounces (or GREEN / WHALE PUTS for fade risk).'
    },
    {
      id: 'super_confluence',
      badge: '🏆 Top 10 Super-Confluence',
      color: '#fbbf24',
      formula: 'Multi-Scanner Overlap across all 9 live pools (Unusual Calls, Gamma Squeeze, Put Sellers, Bearish Puts, Call Writers, Stealth, IV Surge, Flip/Pins, Divergences) · Signal Count ≥ 2',
      meaning: 'Surfaces A++ institutional consensus setups where multiple independent options flow signals fire on the exact same ticker simultaneously.',
      badges: 'BULLISH A++ (2+ bull, 0 bear) · BEARISH A++ (2+ bear, 0 bull) · VOL CONFLUENCE · BATTLEGROUND (bull vs bear conflict) · N× OVERLAP',
      playbook: 'Focus highest conviction on 3×+ BULLISH A++ (e.g. Unusual Calls + Gamma Squeeze + Put Sellers) or BEARISH A++; treat BATTLEGROUND tickers as volatile chop or range-expansion plays.'
    },
    {
      id: 'velocity_10m',
      badge: '⏱️ Top 10 Last 10m Surge',
      color: '#a3e635',
      formula: 'Rolling delta vs snapshot closest to 10 min ago (ΔVol, Δ$, ΔSpot%) · Pace Accel = (ΔVol / WindowMin) ÷ (DayVol / MinsSinceOpen)',
      meaning: 'Cuts through stale morning sweeps to show which non-ETF stocks are experiencing the biggest fresh burst of options flow RIGHT NOW.',
      badges: 'CALL SURGE (≥ 62% ΔC) · PUT SURGE (≤ 38% ΔC) · TWO-WAY BURST · 🔥 X.X× ACCEL · ΔSpot% reaction over the exact measured window',
      playbook: 'Pair with the header "Full Day | Last 10m" sort toggle on any tab to spot midday rotations, news hits, and Power Hour ignitions as they begin.'
    }
  ]
};

export default function OptionsIntelligenceScreener({ onNavigateTab }) {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [activePreset, setActivePreset] = useState('ALL');
  const [minVolTier, setMinVolTier] = useState('ALL'); // 'ALL', 'ACTIVE', 'LIQUID'
  const [searchQuery, setSearchQuery] = useState('');
  const [sortBy, setSortBy] = useState('priority');
  const [showGuideModal, setShowGuideModal] = useState(false);
  const [guideTab, setGuideTab] = useState('presets'); // 'presets', 'metrics', 'vectors'
  const [bfViewMode, setBfViewMode] = useState('COHORT_1_3W'); // 'COHORT_1_3W' or 'ACTIVE_TODAY'
  const [bfOutcomeFilter, setBfOutcomeFilter] = useState('ALL'); // 'ALL', 'STAGE2_GRADUATED', 'STAGE2A_BREAKOUT', 'STAGE1B_ADVANCING', 'BASE_DIGESTION', 'FAILED_BREAKDOWN'
  const [bfVintageFilter, setBfVintageFilter] = useState('ALL'); // 'ALL', '1W_AGO', '2W_AGO', '3W_AGO', 'NEW_THIS_WEEK'
  const [bfFlowFilter, setBfFlowFilter] = useState('ALL'); // 'ALL', 'OPTIONS_TAILWIND', 'VOL_SQUEEZE', 'WHALE_SWEEPS', 'CALL_ACCUMULATION', 'VOL_CRUSH', 'BULLISH_BIAS', 'PUT_HEDGING'
  const [vannaFeedbackMap, setVannaFeedbackMap] = useState({});
  const [vannaFeedbackList, setVannaFeedbackList] = useState([]);
  const [vannaCalibrating, setVannaCalibrating] = useState(false);
  const [showVannaLoopDrawer, setShowVannaLoopDrawer] = useState(false);
  const [scannerLens, setScannerLens] = useState('vanna'); // 'vanna' | 'event_vol' | 'flow' | 'bottom_fisher' | 'walls_confluence'
  const [selectedSector, setSelectedSector] = useState('ALL');
  const [selectedTheme, setSelectedTheme] = useState('ALL');
  const [rotationGroupMode, setRotationGroupMode] = useState('themes'); // 'themes' | 'sectors'
  const [rotationHorizon, setRotationHorizon] = useState('live'); // 'live' | '5d'
  const [showMoneyFlowBrief, setShowMoneyFlowBrief] = useState(true);
  const [showSpyQqqPulse, setShowSpyQqqPulse] = useState(true);
  const [showLiveUnusualBullish, setShowLiveUnusualBullish] = useState(true);
  const [liveStripMode, setLiveStripMode] = useState('unusual'); // 11 live flow modes
  const [liveSortMode, setLiveSortMode] = useState('full_day'); // 'full_day' | 'velocity_10m'
  const [showLedgerOutcomes, setShowLedgerOutcomes] = useState(false);
  const [showSectorStrip, setShowSectorStrip] = useState(true);
  const [setupFeedbackMap, setSetupFeedbackMap] = useState({});
  const [unifiedCalibrating, setUnifiedCalibrating] = useState(false);
  const [rthRefreshing, setRthRefreshing] = useState(false);
  const [autoLiveRth, setAutoLiveRth] = useState(true);
  const [lastClientSync, setLastClientSync] = useState(null);
  const [viewMode, setViewMode] = useState('table'); // 'table' | 'cards'
  const [showRuleBanner, setShowRuleBanner] = useState(false);
  
  // Pagination
  const [currentPage, setCurrentPage] = useState(1);
  const pageSize = 50;

  // Dumper status & scope state
  const [dumpScope, setDumpScope] = useState('all'); // 'all' (6,132+ US optionable) or 'liquid' (top 500)
  const [dumperStatus, setDumperStatus] = useState({ is_running: false, percentage: 0, message: '' });
  const [dumping, setDumping] = useState(false);
  
  // Deep Analytics Modal state
  const [selectedTicker, setSelectedTicker] = useState(null);
  const [deepAnalytics, setDeepAnalytics] = useState(null);
  const [loadingAnalytics, setLoadingAnalytics] = useState(false);
  const [analyticsError, setAnalyticsError] = useState(null);
  const [modalTab, setModalTab] = useState('ai_recommendation'); // 'ai_recommendation', 'greeks_matrix', 'trends_30d', 'strike_curve', 'term_structure', 'unusual'
  const [trendViewMode, setTrendViewMode] = useState('all'); // 'all', 'price_pain', 'oi', 'vol', 'iv_skew', 'gex'
  const [hoveredHistoryIndex, setHoveredHistoryIndex] = useState(null);
  const [hoveredStrike, setHoveredStrike] = useState(null);
  const [strikeViewMode, setStrikeViewMode] = useState('dual_gex_dex'); // 'dual_gex_dex', 'call_put_gex', 'dex', 'oi'
  const [termStructureMetric, setTermStructureMetric] = useState('iv_3d_trend'); // 'iv_3d_trend', 'iv_curve', 'gex_curve', 'oi_curve'
  const [hoveredTsIndex, setHoveredTsIndex] = useState(null);
  const [unusualTypeFilter, setUnusualTypeFilter] = useState('ALL'); // 'ALL', 'CALL', 'PUT'

  // Close active modal cleanly on Escape key
  useEffect(() => {
    const onKeyDown = (e) => {
      if (e.key === 'Escape') {
        if (showGuideModal) setShowGuideModal(false);
        else if (selectedTicker) setSelectedTicker(null);
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [showGuideModal, selectedTicker]);

  const pollIntervalRef = useRef(null);
  const wasRunningRef = useRef(false);
  const wasRthRunningRef = useRef(false);
  const summaryEtagRef = useRef(null);
  const inFlightAnalyticsRef = useRef({});
  const rthSafetyTimerRef = useRef(null);

  // 1. Fetch Summary Data (ETag/304 conditional + gzip transfer for instant sync)
  const fetchSummary = async (silent = false, bypassEtag = false) => {
    try {
      if (!silent) setLoading(true);
      const headers = (!bypassEtag && summaryEtagRef.current)
        ? { 'If-None-Match': summaryEtagRef.current }
        : undefined;
      const res = await fetch('/api/options_screener/summary', { headers });
      if (res.status === 304) {
        setLastClientSync(new Date());
        setError(null);
        return;
      }
      if (!res.ok) throw new Error(`HTTP error ${res.status}`);
      const etag = res.headers.get('ETag');
      if (etag) summaryEtagRef.current = etag;
      const json = await res.json();
      setData(json);
      setLastClientSync(new Date());
      setError(null);
    } catch (err) {
      console.error('Failed to fetch options screener summary:', err);
      if (!silent) setError(err.message);
    } finally {
      if (!silent) setLoading(false);
    }
  };

  // 1c. Phase 1-3 Unified Calibration, RTH Top-150 Live Refresh & Setup Feedback
  const handleRunUnifiedCalibrate = async () => {
    try {
      setUnifiedCalibrating(true);
      const res = await fetch('/api/options_screener/unified_calibrate', { method: 'POST' });
      if (res.ok) {
        await fetchSummary();
      }
    } catch (err) {
      console.error('Unified options calibration error:', err);
    } finally {
      setUnifiedCalibrating(false);
    }
  };

  const handleRthTopRefresh = async () => {
    try {
      setRthRefreshing(true);
      wasRthRunningRef.current = true;
      if (rthSafetyTimerRef.current) clearTimeout(rthSafetyTimerRef.current);
      rthSafetyTimerRef.current = setTimeout(() => {
        setRthRefreshing(false);
        wasRthRunningRef.current = false;
      }, 95000);
      const res = await fetch('/api/options_screener/rth_refresh', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ top_n: 250, async: true }),
      });
      if (res.ok) {
        const json = await res.json();
        if (json.screener) {
          setData(json.screener);
          setLastClientSync(new Date());
          setRthRefreshing(false);
          wasRthRunningRef.current = false;
          if (rthSafetyTimerRef.current) clearTimeout(rthSafetyTimerRef.current);
        }
      } else {
        setRthRefreshing(false);
        wasRthRunningRef.current = false;
      }
    } catch (err) {
      console.error('RTH Top-250 refresh error:', err);
      setRthRefreshing(false);
      wasRthRunningRef.current = false;
    }
  };

  const handleSetupFeedback = async (e, rec, label) => {
    if (e) e.stopPropagation();
    try {
      const res = await fetch('/api/options_screener/setup_feedback', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          ticker: rec.ticker,
          setup_key: activePreset !== 'ALL' ? activePreset : 'WALLS_CONFLUENCE',
          label,
          score: rec.confluence_score || rec.flow_impact_score || 0,
        }),
      });
      if (res.ok) {
        const json = await res.json();
        setSetupFeedbackMap((prev) => ({ ...prev, [rec.ticker]: label }));
        if (json.feedback_summary && data?.unified_calibration) {
          setData((prev) => ({
            ...prev,
            unified_calibration: { ...prev.unified_calibration, feedback_summary: json.feedback_summary },
          }));
        }
      }
    } catch (err) {
      console.error('Setup feedback error:', err);
    }
  };

  // 2. Fetch Dumper Status (adaptive polling: 3s while active, 20s idle)
  const checkDumperStatus = async () => {
    try {
      const res = await fetch('/api/options_screener/status');
      if (res.ok) {
        const json = await res.json();
        const isRunningNow = Boolean(json.is_running);
        const isRthNow = Boolean(json.rth_refresh_running);
        setDumperStatus(json);
        setDumping(isRunningNow);
        if (wasRunningRef.current && !isRunningNow) {
          fetchSummary(true, true);
        }
        if (wasRthRunningRef.current && !isRthNow) {
          setRthRefreshing(false);
          if (rthSafetyTimerRef.current) clearTimeout(rthSafetyTimerRef.current);
          fetchSummary(true, true);
        } else if (isRthNow) {
          setRthRefreshing(true);
        }
        wasRunningRef.current = isRunningNow;
        wasRthRunningRef.current = isRthNow;
      }
    } catch (e) {
      // ignore
    }
  };

  useEffect(() => {
    fetchSummary();
    checkDumperStatus();
    fetch('/api/options_screener/vanna_calibration')
      .then((r) => (r.ok ? r.json() : null))
      .then((cal) => {
        if (cal && Array.isArray(cal.user_feedback)) {
          setVannaFeedbackList(cal.user_feedback);
          const fbMap = {};
          cal.user_feedback.forEach((f) => {
            if (f?.ticker) fbMap[f.ticker] = f;
          });
          setVannaFeedbackMap(fbMap);
        }
      })
      .catch(() => {});

    return () => {
      if (rthSafetyTimerRef.current) clearTimeout(rthSafetyTimerRef.current);
    };
  }, []);

  // Adaptive status polling: fast 3s during dump/RTH refresh, relaxed 20s when idle
  useEffect(() => {
    const ms = (dumping || rthRefreshing) ? 3000 : 20000;
    pollIntervalRef.current = setInterval(() => {
      if (document.visibilityState === 'visible') checkDumperStatus();
    }, ms);
    return () => clearInterval(pollIntervalRef.current);
  }, [dumping, rthRefreshing]);

  // Silent 60s Live RTH summary auto-polling when tab is visible
  useEffect(() => {
    if (!autoLiveRth) return undefined;
    const timer = setInterval(() => {
      if (document.visibilityState === 'visible' && !rthRefreshing && !dumping) {
        fetchSummary(true);
      }
    }, 60000);
    return () => clearInterval(timer);
  }, [autoLiveRth, rthRefreshing, dumping]);

  const handleVannaFeedback = async (e, row, verdict) => {
    if (e) e.stopPropagation();
    try {
      const res = await fetch('/api/options_screener/vanna_feedback', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          ticker: row.ticker,
          verdict,
          regime: row.vanna_rally_regime || 'NEUTRAL',
          vanna_fuel_pct: row.vanna_fuel_pct,
          vanna_rally_score: row.vanna_rally_score,
          reason: verdict === 'FALSE_POSITIVE' ? 'Flagged FP in Vanna Rally Scanner' : 'Confirmed Vanna Rally Winner',
        }),
      });
      if (res.ok) {
        const json = await res.json();
        if (json?.entry) {
          setVannaFeedbackMap((prev) => ({ ...prev, [row.ticker]: json.entry }));
          setVannaFeedbackList((prev) => [...prev.slice(-49), json.entry]);
        }
      }
    } catch (_) {
      /* non-fatal */
    }
  };

  const handleRunVannaCalibration = async () => {
    if (vannaCalibrating) return;
    setVannaCalibrating(true);
    try {
      const res = await fetch('/api/options_screener/vanna_calibrate', { method: 'POST' });
      if (res.ok) {
        await fetchSummary();
      }
    } catch (_) {
      /* non-fatal */
    } finally {
      setVannaCalibrating(false);
    }
  };

  // 3. Trigger Dump Now
  const handleDumpNow = async (scopeToRun = dumpScope) => {
    try {
      setDumping(true);
      wasRunningRef.current = true;
      const res = await fetch('/api/options_screener/dump_now', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ scope: scopeToRun, force: true })
      });
      if (!res.ok) {
        let errorMsg = `HTTP ${res.status}: Failed to start options dump`;
        try {
          const errData = await res.json();
          if (errData?.error) errorMsg = errData.error;
          else if (errData?.message) errorMsg = errData.message;
        } catch (_) {}
        throw new Error(errorMsg);
      }
      await checkDumperStatus();
    } catch (err) {
      alert(`Error starting dump: ${err.message}`);
      wasRunningRef.current = false;
      setDumping(false);
    }
  };

  const handleStopDump = async () => {
    try {
      await fetch('/api/options_screener/stop', { method: 'POST' });
    } catch (_) {
      // ignore
    } finally {
      wasRunningRef.current = false;
      setDumping(false);
      await checkDumperStatus();
    }
  };

  const analyticsCache = useRef({});

  // Background pre-fetch without blocking UI or re-fetching if already present
  const prefetchDeepAnalytics = async (ticker) => {
    if (!ticker || analyticsCache.current[ticker]) return;
    try {
      const res = await fetch(`/api/options_screener/deep_analytics?ticker=${ticker}`);
      if (res.ok) {
        const json = await res.json();
        analyticsCache.current[ticker] = json;
      }
    } catch (e) {
      // Ignore background prefetch network glitches
    }
  };

  // 4. One-Click Deep Analytics Fetch (0ms Instant Cache Hit unless forceRefresh=true)
  const handleOpenDeepAnalytics = async (ticker, preferredTab = null, forceRefresh = false) => {
    setSelectedTicker(ticker);
    setAnalyticsError(null);
    if (preferredTab) {
      setModalTab(preferredTab);
    }
    
    // Instant client-side cache hit: 0ms latency, zero spinner
    if (!forceRefresh && analyticsCache.current[ticker]) {
      setDeepAnalytics(analyticsCache.current[ticker]);
      setLoadingAnalytics(false);
      return;
    }

    setLoadingAnalytics(true);
    try {
      const cacheKey = `${ticker}:${forceRefresh ? '1' : '0'}`;
      let reqPromise = inFlightAnalyticsRef.current[cacheKey];
      if (!reqPromise) {
        const url = `/api/options_screener/deep_analytics?ticker=${ticker}${forceRefresh ? '&refresh=1' : ''}`;
        reqPromise = fetch(url).then(async (res) => {
          if (!res.ok) {
            const errJson = await res.json().catch(() => ({}));
            throw new Error(errJson.error || `HTTP ${res.status}: Failed to load deep analytics`);
          }
          return res.json();
        }).finally(() => {
          delete inFlightAnalyticsRef.current[cacheKey];
        });
        inFlightAnalyticsRef.current[cacheKey] = reqPromise;
      }
      const json = await reqPromise;
      analyticsCache.current[ticker] = json;
      setDeepAnalytics(json);
      setAnalyticsError(null);
    } catch (err) {
      console.error('Error fetching ticker deep options analytics:', err);
      setAnalyticsError(err.message);
    } finally {
      setLoadingAnalytics(false);
    }
  };

  // 4b. Direct Check Stock handler (Search button & Enter key)
  const handleCheckStock = (targetTicker) => {
    const sym = (targetTicker || searchQuery).trim().toUpperCase();
    if (!sym) return;
    handleOpenDeepAnalytics(sym);
  };

  // Reset page to 1 when filters change
  useEffect(() => {
    setCurrentPage(1);
  }, [activePreset, selectedSector, selectedTheme, minVolTier, searchQuery, sortBy, bfViewMode, bfOutcomeFilter, bfVintageFilter, bfFlowFilter]);

  // Helper to check if a record has an active options flow signal (either primary or in multi-label active_signals)
  const hasSignal = (r, sigKey) => {
    if (r.signal === sigKey || r.flow_signal === sigKey) return true;
    if (Array.isArray(r.active_signals) && r.active_signals.includes(sigKey)) return true;
    return false;
  };

  // 5. Filter & Sort Logic
  const filteredRecords = useMemo(() => {
    if (!data || !data.records) return [];
    let list = data.records.filter(r => Number(r.total_vol || 0) >= 1000);

    // Sector & Theme filters
    if (selectedSector !== 'ALL') {
      list = list.filter(r => (r.sector || 'Other') === selectedSector);
    }
    if (selectedTheme !== 'ALL') {
      list = list.filter(r => (r.theme || 'Other') === selectedTheme);
    }

    // Liquidity tier filter (backend already enforces OI >= 1,000 and Vol >= 1,000)
    if (minVolTier === 'ACTIVE') {
      list = list.filter(r => r.total_vol >= 2500);
    } else if (minVolTier === 'LIQUID') {
      list = list.filter(r => r.total_vol >= 10000);
    }

    // Preset filter
    if (activePreset === 'HIGHEST_FLOW_IMPACT') {
      list = list.filter(r => (r.flow_impact_score >= 50 || r.flow_impact_level === 'EXTREME' || r.flow_impact_level === 'HIGH'));
    } else if (activePreset === 'CLEAN_BULLISH_SETUPS') {
      list = list.filter(r => hasSignal(r, 'CLEAN_BULLISH_SETUPS') || (r.is_sound_setup && r.call_vol_pct >= 60.0 && r.is_stage2));
    } else if (activePreset === 'BOTTOM_FISHER') {
      if (bfViewMode === 'COHORT_1_3W') {
        list = list.filter(r => {
          const bfp = r.bf_progression;
          if (!bfp) return false;
          if (bfFlowFilter !== 'ALL' && !hasSignal(r, bfFlowFilter)) return false;
          if (bfVintageFilter === 'NEW_THIS_WEEK') {
            return bfp.week_bucket === 'NEW_THIS_WEEK';
          }
          if (!bfp.has_1_3w_signal) return false;
          if (bfVintageFilter !== 'ALL' && bfp.week_bucket !== bfVintageFilter) return false;
          if (bfOutcomeFilter !== 'ALL' && bfp.outcome_key !== bfOutcomeFilter) return false;
          return true;
        });
      } else {
        list = list.filter(r => {
          const isTodayBf = hasSignal(r, 'BOTTOM_FISHER') || (r.is_bottom_fisher && !r.is_stage2);
          if (!isTodayBf) return false;
          if (bfFlowFilter !== 'ALL' && !hasSignal(r, bfFlowFilter)) return false;
          if (bfOutcomeFilter !== 'ALL' && r.bf_progression?.outcome_key !== bfOutcomeFilter) return false;
          if (bfVintageFilter !== 'ALL' && r.bf_progression?.week_bucket !== bfVintageFilter) return false;
          return true;
        });
      }
    } else if (activePreset === 'EVENT_KINK') {
      list = list.filter(r => r.event_vol_regime === 'EVENT_KINK' || hasSignal(r, 'EVENT_KINK'));
    } else if (activePreset === 'CLEAN_RICH_VRP') {
      list = list.filter(r => r.event_vol_regime === 'CLEAN_RICH_SELL' || hasSignal(r, 'CLEAN_RICH_VRP'));
    } else if (activePreset === 'CLEAN_CHEAP_VRP') {
      list = list.filter(r => r.event_vol_regime === 'CLEAN_CHEAP_BUY' || hasSignal(r, 'CLEAN_CHEAP_VRP'));
    } else if (activePreset === 'POST_CRUSH_RESET') {
      list = list.filter(r => r.event_vol_regime === 'POST_CRUSH_BUY' || hasSignal(r, 'POST_CRUSH_RESET'));
    } else if (activePreset === 'VANNA_RALLY') {
      list = list.filter(r => r.vanna_rally_regime === 'VANNA_IGNITION' || hasSignal(r, 'VANNA_RALLY'));
    } else if (activePreset === 'VANNA_CRUISING') {
      list = list.filter(r => r.vanna_rally_regime === 'VANNA_CRUISING');
    } else if (activePreset === 'VANNA_EXHAUSTED') {
      list = list.filter(r => r.vanna_rally_regime === 'VANNA_EXHAUSTED' || hasSignal(r, 'VANNA_EXHAUSTED'));
    } else if (activePreset !== 'ALL') {
      list = list.filter(r => hasSignal(r, activePreset));
    }

    // Search query across all US stocks
    if (searchQuery.trim()) {
      const q = searchQuery.trim().toUpperCase();
      list = list.filter(r => r.ticker.includes(q));
    }

    const outcomeRank = {
      STAGE2_GRADUATED: 1,
      STAGE2A_BREAKOUT: 2,
      STAGE1B_ADVANCING: 3,
      BASE_DIGESTION: 4,
      FAILED_BREAKDOWN: 5
    };

    // Sorting
    list.sort((a, b) => {
      if (sortBy === 'bf_ret_since_sig') {
        return ((b.bf_progression?.ret_since_signal_pct ?? -999) - (a.bf_progression?.ret_since_signal_pct ?? -999));
      }
      if (sortBy === 'bf_max_gain') {
        return ((b.bf_progression?.max_gain_pct ?? -999) - (a.bf_progression?.max_gain_pct ?? -999));
      }
      if (sortBy === 'bf_ret_1w') {
        return ((b.bf_progression?.ret_1w_pct ?? -999) - (a.bf_progression?.ret_1w_pct ?? -999));
      }
      if (sortBy === 'bf_call_oi_chg') {
        return ((b.bf_progression?.call_oi_chg_since_sig_pct ?? -999) - (a.bf_progression?.call_oi_chg_since_sig_pct ?? -999));
      }
      if (sortBy === 'bf_stage_rank') {
        const rA = outcomeRank[a.bf_progression?.outcome_key] || 9;
        const rB = outcomeRank[b.bf_progression?.outcome_key] || 9;
        if (rA !== rB) return rA - rB;
        return ((b.bf_progression?.ret_since_signal_pct ?? 0) - (a.bf_progression?.ret_since_signal_pct ?? 0));
      }
      if (sortBy === 'flow_impact_score') return (b.flow_impact_score - a.flow_impact_score) || (b.notional_flow - a.notional_flow);
      if (sortBy === 'notional_flow') return (b.notional_flow - a.notional_flow);
      if (sortBy === 'net_delta_flow') return (Math.abs(b.net_delta_flow || 0) - Math.abs(a.net_delta_flow || 0));
      if (sortBy === 'priority') {
        if (activePreset === 'HIGHEST_FLOW_IMPACT') {
          return (b.flow_impact_score - a.flow_impact_score) || (b.notional_flow - a.notional_flow);
        }
        if (activePreset === 'BOTTOM_FISHER' && bfViewMode === 'COHORT_1_3W') {
          const rA = outcomeRank[a.bf_progression?.outcome_key] || 9;
          const rB = outcomeRank[b.bf_progression?.outcome_key] || 9;
          if (rA !== rB) return rA - rB;
          return ((b.bf_progression?.ret_since_signal_pct ?? 0) - (a.bf_progression?.ret_since_signal_pct ?? 0));
        }
        return (a.priority - b.priority) || (b.flow_impact_score - a.flow_impact_score) || (b.vol_ratio - a.vol_ratio);
      }
      if (sortBy === 'vol_ratio') return b.vol_ratio - a.vol_ratio;
      if (sortBy === 'oi_chg_5d_pct') return b.oi_chg_5d_pct - a.oi_chg_5d_pct;
      if (sortBy === 'event_kink_pts') return ((b.event_kink_pts ?? -1) - (a.event_kink_pts ?? -1)) || (b.total_vol - a.total_vol);
      if (sortBy === 'clean_vrp_desc') return ((b.clean_vrp ?? -999) - (a.clean_vrp ?? -999)) || (b.total_vol - a.total_vol);
      if (sortBy === 'clean_vrp_asc') return ((a.clean_vrp ?? 999) - (b.clean_vrp ?? 999)) || (b.total_vol - a.total_vol);
      if (sortBy === 'iv_chg_5d_asc') return ((a.iv_chg_5d ?? 999) - (b.iv_chg_5d ?? 999)) || (b.total_vol - a.total_vol);
      if (sortBy === 'vanna_rally_score') return ((b.vanna_rally_score ?? -1) - (a.vanna_rally_score ?? -1)) || ((b.vanna_fuel_pct ?? -1) - (a.vanna_fuel_pct ?? -1)) || (b.total_vol - a.total_vol);
      if (sortBy === 'vanna_fuel_asc') return ((a.vanna_fuel_pct ?? 999) - (b.vanna_fuel_pct ?? 999)) || (b.total_vol - a.total_vol);
      if (sortBy === 'iv_rank') return b.iv_rank - a.iv_rank;
      if (sortBy === 'skew_rank') return b.skew_rank - a.skew_rank;
      if (sortBy === 'total_vol') return b.total_vol - a.total_vol;
      if (sortBy === 'confluence_score') return ((b.confluence_score || 0) - (a.confluence_score || 0)) || (b.flow_impact_score - a.flow_impact_score);
      if (sortBy === 'whale_stickiness_pct') return ((b.whale_stickiness_pct || 0) - (a.whale_stickiness_pct || 0)) || ((b.repeat_sweep_days || 0) - (a.repeat_sweep_days || 0));
      return 0;
    });

    return list;
  }, [data, activePreset, selectedSector, selectedTheme, minVolTier, searchQuery, sortBy, bfViewMode, bfOutcomeFilter, bfVintageFilter, bfFlowFilter]);

  // Dynamic counts for each preset (supporting multi-signal evaluation)
  const presetCounts = useMemo(() => {
    if (!data || !data.records) return {};
    const recs = data.records.filter(r => Number(r.total_vol || 0) >= 1000);
    return {
      all: recs.length,
      tailwind: recs.filter(r => hasSignal(r, 'OPTIONS_TAILWIND')).length,
      flow_impact: recs.filter(r => (r.flow_impact_score >= 50 || r.flow_impact_level === 'EXTREME' || r.flow_impact_level === 'HIGH')).length,
      clean_bullish: recs.filter(r => hasSignal(r, 'CLEAN_BULLISH_SETUPS') || (r.is_sound_setup && r.call_vol_pct >= 60.0 && r.is_stage2)).length,
      bottom_fisher: recs.filter(r => hasSignal(r, 'BOTTOM_FISHER') || (r.is_bottom_fisher && !r.is_stage2)).length,
      bottom_fisher_1_3w: recs.filter(r => r.bf_progression?.has_1_3w_signal).length,
      vol_squeeze: recs.filter(r => hasSignal(r, 'VOL_SQUEEZE')).length,
      call_acc: recs.filter(r => hasSignal(r, 'CALL_ACCUMULATION')).length,
      put_hedge: recs.filter(r => hasSignal(r, 'PUT_HEDGING')).length,
      vol_crush: recs.filter(r => hasSignal(r, 'VOL_CRUSH')).length,
      whale: recs.filter(r => hasSignal(r, 'WHALE_SWEEPS')).length,
      call_dom: recs.filter(r => hasSignal(r, 'BULLISH_BIAS')).length,
      event_kink: recs.filter(r => r.event_vol_regime === 'EVENT_KINK' || hasSignal(r, 'EVENT_KINK')).length,
      clean_rich_vrp: recs.filter(r => r.event_vol_regime === 'CLEAN_RICH_SELL' || hasSignal(r, 'CLEAN_RICH_VRP')).length,
      clean_cheap_vrp: recs.filter(r => r.event_vol_regime === 'CLEAN_CHEAP_BUY' || hasSignal(r, 'CLEAN_CHEAP_VRP')).length,
      post_crush_reset: recs.filter(r => r.event_vol_regime === 'POST_CRUSH_BUY' || hasSignal(r, 'POST_CRUSH_RESET')).length,
      vanna_rally: recs.filter(r => r.vanna_rally_regime === 'VANNA_IGNITION' || hasSignal(r, 'VANNA_RALLY')).length,
      vanna_cruising: recs.filter(r => r.vanna_rally_regime === 'VANNA_CRUISING').length,
      vanna_exhausted: recs.filter(r => r.vanna_rally_regime === 'VANNA_EXHAUSTED' || hasSignal(r, 'VANNA_EXHAUSTED')).length,
      put_wall_defense: recs.filter(r => hasSignal(r, 'PUT_WALL_DEFENSE')).length,
      call_wall_squeeze: recs.filter(r => hasSignal(r, 'CALL_WALL_SQUEEZE')).length,
      gamma_unclench: recs.filter(r => hasSignal(r, 'GAMMA_UNCLENCH')).length,
      term_backwardation: recs.filter(r => hasSignal(r, 'TERM_BACKWARDATION')).length,
      whale_sticky: recs.filter(r => hasSignal(r, 'WHALE_STICKY')).length,
      super_confluence: recs.filter(r => hasSignal(r, 'SUPER_CONFLUENCE')).length,
      liquid_ticket: recs.filter(r => hasSignal(r, 'LIQUID_TICKET')).length,
    };
  }, [data]);

  // Pagination slicing
  const totalPages = Math.ceil(filteredRecords.length / pageSize) || 1;
  const paginatedRecords = useMemo(() => {
    const start = (currentPage - 1) * pageSize;
    return filteredRecords.slice(start, start + pageSize);
  }, [filteredRecords, currentPage, pageSize]);

  // Auto-prewarm removed to prevent 20-30s concurrent GEX/Alpaca stampedes on load/hover

  // Modal keyboard navigation (Escape to close, Left/Right arrows to flip tickers)
  useEffect(() => {
    const handleKeyDown = (e) => {
      if (!selectedTicker) return;
      if (e.key === 'Escape') {
        setSelectedTicker(null);
        setDeepAnalytics(null);
      } else if (e.key === 'ArrowRight') {
        navigateTicker('next');
      } else if (e.key === 'ArrowLeft') {
        navigateTicker('prev');
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [selectedTicker, paginatedRecords, modalTab]);

  const navigateTicker = (dir) => {
    if (!selectedTicker || !paginatedRecords.length) return;
    const currIdx = paginatedRecords.findIndex(r => r.ticker === selectedTicker);
    if (currIdx === -1) return;
    let nextIdx = dir === 'next' ? currIdx + 1 : currIdx - 1;
    if (nextIdx >= paginatedRecords.length) nextIdx = 0;
    if (nextIdx < 0) nextIdx = paginatedRecords.length - 1;
    const nextSym = paginatedRecords[nextIdx].ticker;
    handleOpenDeepAnalytics(nextSym, modalTab);
  };

  const marketStats = data?.market_stats || {};

  return (
    <div className="options-screener-container">
      {/* COMPACT INSTITUTIONAL COMMAND HEADER + INLINE MARKET KPI STRIP */}
      <div className="opt-cmd-header">
        <div className="opt-cmd-left">
          <div className="opt-cmd-title-row">
            <h2>
              <Globe size={19} color="#38bdf8" />
              All-US Options Intelligence Terminal
            </h2>
            {data && (
              <div className="opt-kpi-strip">
                <span title="Snapshot date from daily dumper"><Calendar size={12} /> {data.latest_date}</span>
                <span title="Active optionable US equities & ETFs">{data.total_symbols} Chains ({data.available_dates_count}D)</span>
                <span title="Aggregate daily contracts">{formatKMB(marketStats.total_options_volume)} Vol</span>
                <span title="Aggregate daily options notional">Notional <strong>${formatKMB(marketStats.total_notional_market_flow)}</strong></span>
                <span style={{ color: (marketStats.avg_iv_rank || 50) > 60 ? '#c084fc' : '#38bdf8' }}>IVR <strong>{marketStats.avg_iv_rank || 50}%</strong></span>
                <span style={{ color: (marketStats.avg_pcr_vol || 1) > 1 ? '#fca5a5' : '#34d399' }}>PCR <strong>{marketStats.avg_pcr_vol || 1.0}</strong></span>
                <span style={{ color: '#fbbf24' }}>High Impact <strong>{marketStats.high_impact_count || 0}</strong></span>
                {(() => {
                  const rm = data.rth_live_meta || {};
                  const isLive = Boolean(rm.live_rth_active);
                  const liveCnt = rm.live_rows_count ?? rm.tickers_refreshed ?? 0;
                  const updTime = rm.updated_at ? String(rm.updated_at).slice(11, 16) : (lastClientSync ? lastClientSync.toTimeString().slice(0, 5) : '—');
                  const sess = rm.market_session || 'EOD';
                  return (
                    <span
                      data-testid="opt-live-rth-pill"
                      className={`opt-live-rth-pill ${isLive ? 'is-live' : 'is-eod'}`}
                      title={`Source: ${rm.feed_source || 'ALPACA_BATCH+TRADIER_NBBO'} | Session: ${sess} | Auto-refresh every ${(rm.refresh_interval_sec || 240) / 60}m RTH | Last RTH update: ${rm.updated_at || 'Pending'}`}
                    >
                      {isLive && <span className="opt-live-dot" />}
                      {isLive
                        ? `LIVE RTH · ${liveCnt} Live · ${updTime}`
                        : `EOD / ${sess} · ${liveCnt} Refreshed · ${updTime}`}
                    </span>
                  );
                })()}
              </div>
            )}
          </div>
        </div>

        <div className="opt-cmd-actions">
          <button
            type="button"
            data-testid="opt-live-rth-btn"
            className="opt-live-btn"
            onClick={handleRthTopRefresh}
            disabled={rthRefreshing || dumping}
            title="Refresh Top-250 liquid leaders right now with live NBBO quotes, Dealer Walls, Gamma Flip & Spreads"
          >
            <RefreshCw size={12} className={rthRefreshing ? 'spin-slow' : ''} />
            <span>{rthRefreshing ? 'Refreshing 250...' : '⚡ Live RTH'}</span>
          </button>
          <button
            type="button"
            data-testid="opt-auto-live-toggle"
            className={`opt-auto-toggle ${autoLiveRth ? 'active' : ''}`}
            onClick={() => setAutoLiveRth((v) => !v)}
            title="Toggle automatic 60-second background UI sync during market hours"
          >
            {autoLiveRth ? 'Auto 60s ON' : 'Auto Off'}
          </button>
          <button
            type="button"
            className="opt-guide-btn"
            onClick={() => {
              setGuideTab('presets');
              setShowGuideModal(true);
            }}
            title="Open complete institutional guide explaining every filter preset, setup formula, column metric, and dealer positioning vector"
          >
            <HelpCircle size={14} />
            <span>Guide</span>
          </button>
          <select
            value={dumpScope}
            onChange={(e) => setDumpScope(e.target.value)}
            disabled={dumperStatus.is_running || dumping}
            className="scope-select compact"
            title="Select equity surveillance coverage"
          >
            <option value="all">All US ({dumperStatus.total_optionable_universe ? dumperStatus.total_optionable_universe.toLocaleString() : '6,132'})</option>
            <option value="liquid">Top 500 Liquid</option>
          </select>
          <button
            className="dump-btn compact"
            onClick={() => handleDumpNow(dumpScope)}
            disabled={dumperStatus.is_running || dumping}
            title="Triggers Alpaca Global Batch options dump across US optionable stocks"
          >
            <RefreshCw size={13} className={dumperStatus.is_running ? 'spin-slow' : ''} />
            <span>{dumperStatus.is_running ? 'Syncing...' : (dumperStatus.dumped_today_full ? 'Re-Sync' : 'Sync Options')}</span>
          </button>
          {(dumperStatus.is_running || dumping) && (
            <button type="button" onClick={handleStopDump} className="opt-stop-btn" title="Stop active dump">
              <X size={13} /> Stop
            </button>
          )}
          {!dumperStatus.is_running ? (
            <span
              data-testid="daily-options-status-pill"
              className={`opt-status-chip ${dumperStatus.dumped_today_full ? 'ok' : dumperStatus.today_tickers_count > 0 ? 'warn' : 'idle'}`}
              title={dumperStatus.daily_status_text || 'Scheduled daily at 6:00 AM CST'}
            >
              {dumperStatus.dumped_today_full ? '✅ Synced Today' : dumperStatus.today_tickers_count > 0 ? '⚠️ Partial' : '🕒 6AM CST'}
            </span>
          ) : (
            <span className="opt-status-chip idle">{dumperStatus.percentage}%</span>
          )}
        </div>
      </div>

      {/* INTELLIGENCE LENS SWITCHER (Eliminates vertical stack bloat) */}
      <div className="opt-lens-bar" data-testid="options-lens-bar">
        <div className="opt-lens-tabs">
          <button
            type="button"
            className={`opt-lens-tab ${scannerLens === 'vanna' ? 'active emerald' : ''}`}
            onClick={() => {
              setScannerLens('vanna');
              if (activePreset === 'BOTTOM_FISHER' || ['EVENT_KINK', 'CLEAN_RICH_VRP', 'CLEAN_CHEAP_VRP', 'POST_CRUSH_RESET'].includes(activePreset)) {
                setActivePreset('ALL');
                setSortBy('priority');
                setCurrentPage(1);
              }
            }}
          >
            🔥 Vanna Rally (OOS 4/4)
            <span className="opt-lens-cnt">{data?.vanna_rally_summary?.ignition_count ?? (presetCounts.vanna_rally || 0)} Ign · {data?.vanna_rally_summary?.exhausted_count ?? (presetCounts.vanna_exhausted || 0)} Empty</span>
          </button>
          <button
            type="button"
            className={`opt-lens-tab ${scannerLens === 'event_vol' ? 'active cyan' : ''}`}
            onClick={() => {
              setScannerLens('event_vol');
              if (activePreset === 'BOTTOM_FISHER' || activePreset.startsWith('VANNA_')) {
                setActivePreset('ALL');
                setSortBy('priority');
                setCurrentPage(1);
              }
            }}
          >
            ⚡ Event Vol &amp; Clean VRP
            <span className="opt-lens-cnt">{data?.event_vol_summary?.event_kink_count || 0} Kink · {data?.event_vol_summary?.clean_cheap_count || 0} Cheap</span>
          </button>
          <button
            type="button"
            className={`opt-lens-tab ${scannerLens === 'flow' ? 'active amber' : ''}`}
            onClick={() => {
              setScannerLens('flow');
              if (activePreset === 'BOTTOM_FISHER' || activePreset.startsWith('VANNA_')) {
                setActivePreset('ALL');
                setSortBy('priority');
                setCurrentPage(1);
              }
            }}
          >
            🌊 Institutional Flow &amp; Sweeps
            <span className="opt-lens-cnt">{presetCounts.flow_impact || 0} High Impact · {presetCounts.whale || 0} Whales</span>
          </button>
          <button
            type="button"
            className={`opt-lens-tab ${scannerLens === 'bottom_fisher' ? 'active purple' : ''}`}
            onClick={() => {
              setScannerLens('bottom_fisher');
              setActivePreset('BOTTOM_FISHER');
              setBfViewMode('COHORT_1_3W');
              setBfOutcomeFilter('ALL');
              setBfVintageFilter('ALL');
              setSortBy('flow_impact_score');
              setCurrentPage(1);
            }}
          >
            🎣 Bottom-Fisher (1–3W)
            <span className="opt-lens-cnt">{presetCounts.bottom_fisher_1_3w || 0} Cohort · {presetCounts.bottom_fisher || 0} Today</span>
          </button>
          <button
            type="button"
            className={`opt-lens-tab ${scannerLens === 'walls_confluence' ? 'active cyan' : ''}`}
            onClick={() => {
              setScannerLens('walls_confluence');
              if (activePreset === 'BOTTOM_FISHER' || activePreset.startsWith('VANNA_')) {
                setActivePreset('ALL');
                setSortBy('confluence_score');
                setCurrentPage(1);
              }
            }}
          >
            🏛️ Dealer Walls &amp; Confluence
            <span className="opt-lens-cnt">
              {data?.walls_summary?.live_walls_count || 0} Walls · {presetCounts.whale_sticky || 0} Sticky · {presetCounts.super_confluence || 0} Fusion
            </span>
          </button>
        </div>

        <div className="opt-view-toggle">
          <button
            type="button"
            data-testid="toggle-spy-qqq-pulse-btn"
            className={`opt-view-btn ${showSpyQqqPulse ? 'active' : ''}`}
            onClick={() => setShowSpyQqqPulse((v) => !v)}
            title="Toggle Live SPY & QQQ Options Flow + Technical Positioning Widget"
          >
            🏛️ SPY/QQQ
          </button>
          <button
            type="button"
            className={`opt-view-btn ${showMoneyFlowBrief ? 'active' : ''}`}
            onClick={() => setShowMoneyFlowBrief((v) => !v)}
            title="Toggle Live Institutional Money Flow & Rotation Desk Brief"
          >
            💬 Flow Brief
          </button>
          <button
            type="button"
            className={`opt-view-btn ${showSectorStrip ? 'active' : ''}`}
            onClick={() => setShowSectorStrip((v) => !v)}
            title="Toggle Sector & Theme Rotation Heatmap Strip"
          >
            🧭 Sectors/Themes
          </button>
          <button
            type="button"
            className={`opt-view-btn ${viewMode === 'table' ? 'active' : ''}`}
            onClick={() => setViewMode('table')}
            title="High-density interactive terminal table"
          >
            ☰ Table
          </button>
          <button
            type="button"
            data-testid="options-view-cards-btn"
            className={`opt-view-btn ${viewMode === 'cards' ? 'active' : ''}`}
            onClick={() => setViewMode('cards')}
            title="Institutional multi-metric stock cards"
          >
            ⊞ Cards
          </button>
        </div>
      </div>

      {/* LIVE SPY & QQQ BIG-MONEY OPTIONS FLOW + TECHNICAL POSITIONING */}
      <SpyQqqPositioningWidget
        visible={showSpyQqqPulse}
        onToggleVisible={() => setShowSpyQqqPulse((v) => !v)}
        onInspectTicker={(tk, tab) => handleOpenDeepAnalytics(tk, tab || 'strike_curve')}
      />

      {/* MONEY FLOW & ROTATION DESK COMMENTARY BRIEF */}
      {showMoneyFlowBrief && data?.money_flow_commentary && (() => {
        const mfc = data.money_flow_commentary;
        const isLiveRot = rotationHorizon === 'live';
        const activeMfc = (isLiveRot ? mfc.live_rotation : mfc.trend_5d) || mfc;
        const rthMeta = data?.rth_live_meta || {};
        const rthTimeStr = rthMeta.updated_at ? String(rthMeta.updated_at).split(' ')[1]?.slice(0, 5) || rthMeta.updated_at : null;
        return (
          <div className="opt-flow-brief-card" data-testid="money-flow-commentary-card">
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.5rem' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: '0.55rem', flexWrap: 'wrap' }}>
                <strong style={{ fontSize: '0.84rem', color: '#f8fafc' }}>🧭 Money-Flow &amp; Rotation Desk Brief</strong>
                <span
                  style={{
                    fontSize: '0.7rem', fontWeight: 800, padding: '2px 8px', borderRadius: '999px',
                    background: `${mfc.regime_color || '#38bdf8'}20`,
                    color: mfc.regime_color || '#38bdf8',
                    border: `1px solid ${mfc.regime_color || '#38bdf8'}55`,
                  }}
                >
                  {mfc.regime_badge}
                </span>
                <span
                  data-testid="rotation-freshness-badge"
                  style={{
                    fontSize: '0.67rem', fontWeight: 700, fontFamily: 'monospace',
                    padding: '2px 8px', borderRadius: '999px',
                    background: rthMeta.live_rth_active ? 'rgba(16,185,129,0.14)' : 'rgba(148,163,184,0.14)',
                    color: rthMeta.live_rth_active ? '#34d399' : '#cbd5e1',
                    border: `1px solid ${rthMeta.live_rth_active ? 'rgba(16,185,129,0.42)' : 'rgba(148,163,184,0.3)'}`,
                  }}
                  title={`Overlay updated: ${rthMeta.updated_at || data.latest_date} · Feed: ${rthMeta.feed_source || 'DB'}`}
                >
                  {rthMeta.live_rth_active
                    ? `🟢 LIVE RTH · ${rthTimeStr || 'NOW'} (${rthMeta.live_rows_count || 0} live)`
                    : `🕒 As of ${rthMeta.updated_at || data.latest_date}`}
                </span>
              </div>
              <div style={{ display: 'flex', alignItems: 'center', gap: '0.65rem', flexWrap: 'wrap' }}>
                <div
                  data-testid="rotation-horizon-toggle"
                  style={{ display: 'inline-flex', background: 'rgba(15,23,42,0.85)', border: '1px solid rgba(148,163,184,0.28)', borderRadius: '999px', padding: '2px' }}
                >
                  <button
                    type="button"
                    data-testid="rotation-horizon-live"
                    onClick={() => setRotationHorizon('live')}
                    style={{
                      border: 'none', borderRadius: '999px', padding: '3px 9px', fontSize: '0.68rem', fontWeight: 700, cursor: 'pointer',
                      background: isLiveRot ? 'rgba(16,185,129,0.22)' : 'transparent',
                      color: isLiveRot ? '#6ee7b7' : '#94a3b8',
                    }}
                  >
                    ⚡ Today&apos;s Live Rotation
                  </button>
                  <button
                    type="button"
                    data-testid="rotation-horizon-5d"
                    onClick={() => setRotationHorizon('5d')}
                    style={{
                      border: 'none', borderRadius: '999px', padding: '3px 9px', fontSize: '0.68rem', fontWeight: 700, cursor: 'pointer',
                      background: !isLiveRot ? 'rgba(56,189,248,0.22)' : 'transparent',
                      color: !isLiveRot ? '#7dd3fc' : '#94a3b8',
                    }}
                  >
                    📅 5D Trend
                  </button>
                </div>
                <div style={{ display: 'flex', gap: '0.5rem', fontSize: '0.71rem', fontFamily: 'monospace', flexWrap: 'wrap' }}>
                  <span style={{ color: (mfc.single_stock_net_delta || 0) >= 0 ? '#34d399' : '#f87171', fontWeight: 700 }}>
                    Equities ({mfc.single_stock_count}): {formatSignedCompact(mfc.single_stock_net_delta, true)} Δ · {mfc.single_stock_call_pct}%C
                  </span>
                  <span style={{ color: '#475569' }}>|</span>
                  <span style={{ color: (mfc.etf_net_delta || 0) >= 0 ? '#34d399' : '#f87171', fontWeight: 700 }}>
                    Index/ETFs ({mfc.etf_count}): {formatSignedCompact(mfc.etf_net_delta, true)} Δ · {mfc.etf_call_pct}%C
                  </span>
                </div>
              </div>
            </div>

            <div className="opt-flow-brief-grid">
              <div className="opt-flow-side-box" style={{ borderColor: 'rgba(16,185,129,0.28)' }}>
                <div style={{ fontSize: '0.71rem', fontWeight: 800, color: '#34d399', marginBottom: '0.35rem' }}>
                  {isLiveRot
                    ? '🟢 Rotating In Today (Fresh 1D Flow & ΔCall% vs 5D)'
                    : '🟢 Getting Stronger (5D Inflows & Call Accumulation)'}
                </div>
                <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.35rem' }}>
                  {(activeMfc.strongest_themes || []).map((t) => (
                    <button
                      key={`st-${t.theme}`}
                      type="button"
                      className={`opt-flow-chip-btn ${selectedTheme === t.theme ? 'active' : ''}`}
                      onClick={() => {
                        setRotationGroupMode('themes');
                        setSelectedTheme((prev) => (prev === t.theme ? 'ALL' : t.theme));
                        setCurrentPage(1);
                      }}
                      title={`Filter by Theme: ${t.theme} (${t.top_tickers?.join(', ')})`}
                    >
                      <span style={{ fontWeight: 700 }}>{t.theme}</span>
                      <span style={{ fontFamily: 'monospace', color: '#34d399', fontWeight: 700 }}>
                        {isLiveRot
                          ? `${(t.avg_ret_1d || 0) >= 0 ? '+' : ''}${Number(t.avg_ret_1d || 0).toFixed(2)}% 1D · ${(t.avg_call_delta_5d || 0) >= 0 ? '+' : ''}${Number(t.avg_call_delta_5d || 0).toFixed(1)}% ΔC`
                          : `${formatSignedCompact(t.net_delta_flow, true)}Δ · ${t.avg_call_vol_pct}%C`}
                      </span>
                    </button>
                  ))}
                  {(activeMfc.strongest_sectors || []).slice(0, 2).map((s) => (
                    <button
                      key={`ss-${s.sector}`}
                      type="button"
                      className={`opt-flow-chip-btn ${selectedSector === s.sector ? 'active' : ''}`}
                      onClick={() => {
                        setRotationGroupMode('sectors');
                        setSelectedSector((prev) => (prev === s.sector ? 'ALL' : s.sector));
                        setCurrentPage(1);
                      }}
                      title={`Filter by Sector: ${s.sector}`}
                    >
                      <span style={{ color: '#94a3b8' }}>Sector:</span>
                      <span style={{ fontWeight: 700 }}>{s.sector}</span>
                      <span style={{ fontFamily: 'monospace', color: '#34d399' }}>
                        {isLiveRot
                          ? `${(s.live_rotation_score || 0) >= 0 ? '+' : ''}${s.live_rotation_score ?? s.strength_score}`
                          : `${(s.strength_score || 0) >= 0 ? '+' : ''}${s.strength_score}`}
                      </span>
                    </button>
                  ))}
                </div>
              </div>

              <div className="opt-flow-side-box" style={{ borderColor: 'rgba(239,68,68,0.28)' }}>
                <div style={{ fontSize: '0.71rem', fontWeight: 800, color: '#f87171', marginBottom: '0.35rem' }}>
                  {isLiveRot
                    ? '🔴 Rotating Out Today (Fresh Lagging & Put Tilt vs 5D)'
                    : '🔴 Getting Weaker / Hedged (5D Outflows & Put Tilt)'}
                </div>
                <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.35rem' }}>
                  {(activeMfc.weakest_themes || []).map((t) => (
                    <button
                      key={`wt-${t.theme}`}
                      type="button"
                      className={`opt-flow-chip-btn ${selectedTheme === t.theme ? 'active' : ''}`}
                      onClick={() => {
                        setRotationGroupMode('themes');
                        setSelectedTheme((prev) => (prev === t.theme ? 'ALL' : t.theme));
                        setCurrentPage(1);
                      }}
                      title={`Filter by Theme: ${t.theme} (${t.top_tickers?.join(', ')})`}
                    >
                      <span style={{ fontWeight: 700 }}>{t.theme}</span>
                      <span style={{ fontFamily: 'monospace', color: '#f87171', fontWeight: 700 }}>
                        {isLiveRot
                          ? `${(t.avg_ret_1d || 0) >= 0 ? '+' : ''}${Number(t.avg_ret_1d || 0).toFixed(2)}% 1D · ${(t.avg_call_delta_5d || 0) >= 0 ? '+' : ''}${Number(t.avg_call_delta_5d || 0).toFixed(1)}% ΔC`
                          : `${formatSignedCompact(t.net_delta_flow, true)}Δ · ${t.avg_call_vol_pct}%C`}
                      </span>
                    </button>
                  ))}
                  {(activeMfc.weakest_sectors || []).slice(0, 2).map((s) => (
                    <button
                      key={`ws-${s.sector}`}
                      type="button"
                      className={`opt-flow-chip-btn ${selectedSector === s.sector ? 'active' : ''}`}
                      onClick={() => {
                        setRotationGroupMode('sectors');
                        setSelectedSector((prev) => (prev === s.sector ? 'ALL' : s.sector));
                        setCurrentPage(1);
                      }}
                      title={`Filter by Sector: ${s.sector}`}
                    >
                      <span style={{ color: '#94a3b8' }}>Sector:</span>
                      <span style={{ fontWeight: 700 }}>{s.sector}</span>
                      <span style={{ fontFamily: 'monospace', color: '#f87171' }}>
                        {isLiveRot ? (s.live_rotation_score ?? s.strength_score) : s.strength_score}
                      </span>
                    </button>
                  ))}
                </div>
              </div>
            </div>

            <ul className="opt-flow-bullets">
              {(activeMfc.bullets || mfc.bullets || []).map((b, i) => (
                <li key={i}>{b}</li>
              ))}
            </ul>
          </div>
        );
      })()}

      {/* TOP 10 LIVE FLOW SCANNERS (11 MODES · SINCE 9:30 AM ET + LAST 10M VELOCITY) */}
      {data?.rth_live_meta && (() => {
        const lub = data?.live_unusual_bullish || {};
        const lgs = data?.live_gamma_squeeze || {};
        const lbe = data?.live_unusual_bearish || {};
        const lps = data?.live_put_sellers || {};
        const lst = data?.live_stealth_accumulation || {};
        const liv = data?.live_iv_surge || {};
        const lfp = data?.live_gamma_flip_pins || {};
        const lcw = data?.live_call_writers || {};
        const lsr = data?.live_sector_rotation || {};
        const lsc = data?.live_super_confluence || {};
        const lvs = data?.live_velocity_surge || {};
        const rthMeta = data?.rth_live_meta || {};

        const sortLive = (arr) => {
          const list = Array.isArray(arr) ? [...arr] : [];
          if (liveSortMode !== 'velocity_10m') return list;
          return list.sort((a, b) => {
            const dp = Number(b?.delta_10m_prem || 0) - Number(a?.delta_10m_prem || 0);
            if (Math.abs(dp) > 0.5) return dp;
            return Number(b?.delta_10m_vol || 0) - Number(a?.delta_10m_vol || 0);
          });
        };

        const topUnusual = Array.isArray(lub.top_10) && lub.top_10.length > 0
          ? lub.top_10
          : (Array.isArray(lub.top_5) ? lub.top_5 : []);
        const topGamma = Array.isArray(lgs.top_10) ? lgs.top_10 : [];
        const topBearish = Array.isArray(lbe.top_10) ? lbe.top_10 : [];
        const topPutSellers = Array.isArray(lps.top_10) ? lps.top_10 : [];
        const topStealth = Array.isArray(lst.top_10) ? lst.top_10 : [];
        const topIvSurge = Array.isArray(liv.top_10) ? liv.top_10 : [];
        const topFlipPins = Array.isArray(lfp.top_10) ? lfp.top_10 : [];
        const topCallWriters = Array.isArray(lcw.top_10) ? lcw.top_10 : [];
        const topSuper = Array.isArray(lsc.top_10) ? lsc.top_10 : [];
        const topVelocity = Array.isArray(lvs.top_10) ? lvs.top_10 : [];
        const sectorList = Array.isArray(lsr.sectors) ? lsr.sectors : [];
        const divList = Array.isArray(lsr.divergences) ? lsr.divergences : [];

        const isGammaMode = liveStripMode === 'gamma';
        const fmtPrem = (val) => {
          const n = Number(val || 0);
          const abs = Math.abs(n);
          const sign = n < 0 ? '-' : '';
          if (abs >= 1e6) return `${sign}$${(abs / 1e6).toFixed(2)}M`;
          return `${sign}$${Math.round(abs / 1e3)}K`;
        };

        const modeDefs = [
          { key: 'super_confluence', label: '🏆 Super-Confluence', count: topSuper.length, activeCls: 'active-super', meta: lsc, qualLabel: 'confluence', items: topSuper, accent: '#fde68a', accentBg: 'rgba(245,158,11,0.18)', accentBd: 'rgba(251,191,36,0.52)' },
          { key: 'velocity_10m', label: '⏱️ Last 10m Surge', count: topVelocity.length, activeCls: 'active-velocity', meta: lvs, qualLabel: 'surge', items: topVelocity, accent: '#bef264', accentBg: 'rgba(132,204,22,0.16)', accentBd: 'rgba(163,230,53,0.48)' },
          { key: 'unusual', label: '🔥 Unusual Calls', count: topUnusual.length, activeCls: 'active-unusual', meta: lub, qualLabel: 'bullish', items: topUnusual, accent: '#34d399', accentBg: 'rgba(16,185,129,0.16)', accentBd: 'rgba(16,185,129,0.45)' },
          { key: 'gamma', label: '⚡ Gamma Squeezes', count: topGamma.length, activeCls: 'active-gamma', meta: lgs, qualLabel: 'squeeze', items: topGamma, accent: '#d8b4fe', accentBg: 'rgba(168,85,247,0.16)', accentBd: 'rgba(168,85,247,0.45)' },
          { key: 'bearish_puts', label: '🩸 Bearish Puts', count: topBearish.length, activeCls: 'active-bearish', meta: lbe, qualLabel: 'bearish', items: topBearish, accent: '#fda4af', accentBg: 'rgba(244,63,94,0.16)', accentBd: 'rgba(251,113,133,0.45)' },
          { key: 'put_sellers', label: '🏦 Put Sellers', count: topPutSellers.length, activeCls: 'active-put-sell', meta: lps, qualLabel: 'put-seller', items: topPutSellers, accent: '#67e8f9', accentBg: 'rgba(6,182,212,0.16)', accentBd: 'rgba(34,211,238,0.45)' },
          { key: 'stealth', label: '🤫 Stealth Flow', count: topStealth.length, activeCls: 'active-stealth', meta: lst, qualLabel: 'stealth', items: topStealth, accent: '#fcd34d', accentBg: 'rgba(245,158,11,0.16)', accentBd: 'rgba(251,191,36,0.45)' },
          { key: 'iv_surge', label: '💣 IV Surge', count: topIvSurge.length, activeCls: 'active-iv-surge', meta: liv, qualLabel: 'IV-surge', items: topIvSurge, accent: '#fdba74', accentBg: 'rgba(249,115,22,0.16)', accentBd: 'rgba(251,146,60,0.45)' },
          { key: 'flip_pins', label: '🧲 Flip & Pins', count: topFlipPins.length, activeCls: 'active-flip-pin', meta: lfp, qualLabel: 'flip/pin', items: topFlipPins, accent: '#93c5fd', accentBg: 'rgba(59,130,246,0.16)', accentBd: 'rgba(96,165,250,0.45)' },
          { key: 'call_writers', label: '⚠️ Call Writers', count: topCallWriters.length, activeCls: 'active-call-write', meta: lcw, qualLabel: 'call-writer', items: topCallWriters, accent: '#f9a8d4', accentBg: 'rgba(236,72,153,0.16)', accentBd: 'rgba(244,114,182,0.45)' },
          { key: 'sector_flow', label: '🌊 Sector Flow', count: sectorList.length, activeCls: 'active-sector', meta: lsr, qualLabel: 'sector', items: sectorList, accent: '#5eead4', accentBg: 'rgba(20,184,166,0.16)', accentBd: 'rgba(45,212,191,0.45)' },
        ];
        const curDef = modeDefs.find((m) => m.key === liveStripMode) || modeDefs[0];
        const activeMeta = curDef.meta || {};
        const activeItems = curDef.items || [];
        const isLiveRth = Boolean(rthMeta.live_rth_active);

        const renderEmpty = (msg) => (
          <div className="opt-live-unusual-empty">
            <span>{msg}</span>
            <button
              type="button"
              className="opt-live-unusual-btn"
              onClick={handleRthTopRefresh}
              disabled={rthRefreshing || dumping}
            >
              {rthRefreshing ? 'Scanning...' : '⚡ Scan Now'}
            </button>
          </div>
        );

        const renderVelAndConfBadges = (item) => {
          const confCnt = Number(item?.confluence_count || 0);
          const confTags = Array.isArray(item?.confluence_tags) ? item.confluence_tags : [];
          const dPrem = Number(item?.delta_10m_prem || 0);
          const wMin = Math.round(Number(item?.delta_10m_window_min || 10));
          const accel = Number(item?.velocity_accel || 1);
          const hasDelta = Boolean(item?.has_delta_baseline);
          if (confCnt < 2 && dPrem < 25000) return null;
          return (
            <div className="opt-lu-meta-badges">
              {confCnt >= 2 && (
                <span
                  className="opt-lu-conf-pill"
                  title={`Overlapping live scanners: ${confTags.join(' · ')}`}
                >
                  🏆 {confCnt}× Overlap
                </span>
              )}
              {dPrem >= 25000 && (
                <span
                  className="opt-lu-vel-pill"
                  title={hasDelta ? `Fresh flow in the last ${wMin} min (${accel.toFixed(1)}× session avg pace)` : 'Estimated 10-min pace (waiting for next scan delta)'}
                >
                  ⏱️ +{fmtPrem(dPrem)}/{wMin}m{hasDelta && accel >= 1.3 ? ` (${accel.toFixed(1)}×)` : ''}
                </span>
              )}
            </div>
          );
        };

        const renderCardHead = (item, idx, rankStyle, scoreStyle, scoreTitle) => {
          const chg = item.day_change_pct != null ? Number(item.day_change_pct) : null;
          return (
            <div>
              <div className="opt-lu-row">
                <div style={{ display: 'flex', alignItems: 'center', gap: '0.35rem', minWidth: 0 }}>
                  <span className="opt-lu-rank" style={rankStyle}>#{idx + 1}</span>
                  <strong style={{ fontSize: '0.94rem', color: '#f8fafc' }}>{item.ticker}</strong>
                  <span style={{ fontSize: '0.73rem', color: '#cbd5e1', fontFamily: 'monospace' }}>
                    ${Number(item.spot_price || 0).toFixed(2)}
                  </span>
                  {chg != null && (
                    <span style={{ fontSize: '0.66rem', fontWeight: 700, fontFamily: 'monospace', color: chg >= 0 ? '#34d399' : '#f87171' }}>
                      {chg >= 0 ? '+' : ''}{chg.toFixed(1)}%
                    </span>
                  )}
                </div>
                <span className="opt-lu-score" style={scoreStyle} title={scoreTitle}>
                  {Math.round(item.score || 0)}
                </span>
              </div>
              {liveStripMode !== 'super_confluence' && liveStripMode !== 'velocity_10m' && renderVelAndConfBadges(item)}
            </div>
          );
        };

        return (
          <div
            className={`opt-live-unusual-panel ${isGammaMode ? 'opt-live-gamma-panel' : ''}`}
            data-testid="live-unusual-bullish-panel"
          >
            <div className="opt-live-unusual-header">
              <div style={{ display: 'flex', alignItems: 'center', gap: '0.55rem', flexWrap: 'wrap' }}>
                <div className="opt-live-mode-tabs" data-testid="live-strip-mode-toggle">
                  {modeDefs.map((m) => (
                    <button
                      key={m.key}
                      type="button"
                      data-testid={`live-mode-${m.key}`}
                      className={`opt-live-mode-tab ${liveStripMode === m.key ? m.activeCls : ''}`}
                      onClick={() => setLiveStripMode(m.key)}
                    >
                      {m.label} ({m.count})
                    </button>
                  ))}
                </div>
                <span
                  data-testid="live-unusual-status-pill"
                  style={{
                    fontSize: '0.67rem',
                    fontWeight: 700,
                    fontFamily: 'monospace',
                    padding: '2px 8px',
                    borderRadius: '999px',
                    background: isLiveRth ? curDef.accentBg : 'rgba(148,163,184,0.14)',
                    color: isLiveRth ? curDef.accent : '#cbd5e1',
                    border: `1px solid ${isLiveRth ? curDef.accentBd : 'rgba(148,163,184,0.3)'}`,
                  }}
                >
                  {isLiveRth
                    ? `🟢 LIVE SINCE 9:30 AM ET · Updated ${activeMeta.updated_at_et || lub.updated_at_et || 'NOW'} · ${activeMeta.tickers_scanned || lub.tickers_scanned || 250} chains`
                    : `🕒 Last RTH Session (${activeMeta.session_date || data.latest_date}) · Updated ${activeMeta.updated_at_et || rthMeta.updated_at || '—'}`}
                </span>
                {activeMeta.total_qualifying_tickers > 0 && (
                  <span style={{ fontSize: '0.66rem', color: '#94a3b8', fontFamily: 'monospace' }}>
                    {curDef.key === 'sector_flow'
                      ? `${activeMeta.total_qualifying_tickers} sector${activeMeta.total_qualifying_tickers === 1 ? '' : 's'} active`
                      : `${activeMeta.total_qualifying_tickers} ${curDef.qualLabel} ticker${activeMeta.total_qualifying_tickers === 1 ? '' : 's'} qualified`}
                    {activeMeta.strict_count != null && activeItems.length > 0 ? ` (${activeMeta.strict_count}/${activeItems.length} strict)` : ''}
                  </span>
                )}
              </div>
              <div style={{ display: 'flex', alignItems: 'center', gap: '0.45rem', flexWrap: 'wrap' }}>
                {liveStripMode !== 'sector_flow' && liveStripMode !== 'velocity_10m' && (
                  <div className="opt-live-sort-toggle" data-testid="live-velocity-sort-toggle" title="Toggle ranking between Full Day conviction and Last 10-Min live flow surge">
                    <button
                      type="button"
                      data-testid="live-sort-full_day"
                      className={`opt-live-sort-btn ${liveSortMode === 'full_day' ? 'active-day' : ''}`}
                      onClick={() => setLiveSortMode('full_day')}
                    >
                      📊 Full Day
                    </button>
                    <button
                      type="button"
                      data-testid="live-sort-velocity_10m"
                      className={`opt-live-sort-btn ${liveSortMode === 'velocity_10m' ? 'active' : ''}`}
                      onClick={() => setLiveSortMode('velocity_10m')}
                    >
                      ⏱️ Last 10m
                    </button>
                  </div>
                )}
                <button
                  type="button"
                  data-testid="live-flow-guide-btn"
                  className="opt-live-unusual-btn"
                  onClick={() => {
                    setGuideTab('liveFlow');
                    setShowGuideModal(true);
                  }}
                  title="Open guide explaining all 11 Live Flow Scanners, formulas, badges & playbooks"
                >
                  ℹ️ Guide
                </button>
                <button
                  type="button"
                  className="opt-live-unusual-btn"
                  onClick={handleRthTopRefresh}
                  disabled={rthRefreshing || dumping}
                  title="Scan Top-250 live chains for all 11 intraday options flow signals since 9:30 AM ET"
                >
                  {rthRefreshing ? 'Scanning...' : '⚡ Refresh'}
                </button>
                <button
                  type="button"
                  className="opt-live-unusual-btn"
                  onClick={() => setShowLiveUnusualBullish((v) => !v)}
                >
                  {showLiveUnusualBullish ? '▲ Hide' : '▼ Show'}
                </button>
              </div>
            </div>

            {showLiveUnusualBullish && (
              liveStripMode === 'super_confluence' ? (
                topSuper.length > 0 ? (
                  <div className="opt-live-unusual-grid">
                    {sortLive(topSuper).map((sc, idx) => {
                      const isBullA = sc.alignment === 'BULLISH_A_PLUS';
                      const isBearA = sc.alignment === 'BEARISH_A_PLUS';
                      const isBattle = sc.alignment === 'BATTLEGROUND';
                      const borderC = isBullA ? 'rgba(251,191,36,0.55)' : isBearA ? 'rgba(244,63,94,0.5)' : isBattle ? 'rgba(168,85,247,0.45)' : 'rgba(56,189,248,0.42)';
                      const ngVal = Number(sc.net_gex || 0);
                      const sigs = Array.isArray(sc.signals) ? sc.signals : [];
                      return (
                        <div
                          key={`super-${sc.ticker}-${idx}`}
                          role="button"
                          tabIndex={0}
                          data-testid={`live-super-card-${idx + 1}`}
                          className="opt-live-unusual-card"
                          style={{ borderColor: borderC }}
                          onClick={() => handleOpenDeepAnalytics(sc.ticker, 'strike_curve')}
                          onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') handleOpenDeepAnalytics(sc.ticker, 'strike_curve'); }}
                        >
                          {renderCardHead(
                            sc,
                            idx,
                            { color: '#fde68a', background: 'rgba(245,158,11,0.2)' },
                            { color: '#fde68a', background: 'rgba(245,158,11,0.22)', borderColor: 'rgba(251,191,36,0.55)' },
                            'Super-Confluence Score'
                          )}
                          <div className="opt-lu-badges-row">
                            <span
                              className="opt-lu-mini-pill"
                              style={{
                                color: isBullA ? '#fde68a' : isBearA ? '#fda4af' : isBattle ? '#d8b4fe' : '#7dd3fc',
                                background: isBullA ? 'rgba(245,158,11,0.2)' : isBearA ? 'rgba(244,63,94,0.18)' : isBattle ? 'rgba(168,85,247,0.18)' : 'rgba(14,165,233,0.18)',
                                borderColor: borderC,
                                fontWeight: 800,
                              }}
                            >
                              {sc.alignment_label}
                            </span>
                            <span className="opt-lu-conf-pill">{sc.signal_count}× OVERLAP</span>
                          </div>
                          <div className="opt-lu-badges-row" style={{ marginTop: 2 }}>
                            {sigs.map((sg) => (
                              <span
                                key={sg.key}
                                className="opt-lu-mini-pill"
                                style={{
                                  color: sg.polarity === 'BULL' ? '#6ee7b7' : sg.polarity === 'BEAR' ? '#fda4af' : '#fcd34d',
                                  background: sg.polarity === 'BULL' ? 'rgba(16,185,129,0.13)' : sg.polarity === 'BEAR' ? 'rgba(244,63,94,0.13)' : 'rgba(245,158,11,0.13)',
                                  borderColor: sg.polarity === 'BULL' ? 'rgba(16,185,129,0.38)' : sg.polarity === 'BEAR' ? 'rgba(244,63,94,0.38)' : 'rgba(245,158,11,0.38)',
                                }}
                              >
                                {sg.badge}
                              </span>
                            ))}
                          </div>
                          {sc.best_contract && (
                            <div className="opt-lu-metrics">
                              <strong style={{ color: isBearA ? '#fb7185' : '#34d399' }}>
                                ${sc.best_contract.strike}{sc.best_contract.opt_code} ({sc.best_contract.dte}d)
                              </strong>
                              <span style={{ color: '#94a3b8' }}>
                                {fmtPrem(sc.best_contract.est_premium)} · GEX {ngVal >= 0 ? '+' : '-'}${Math.abs(ngVal).toFixed(1)}M
                              </span>
                            </div>
                          )}
                          <div className="opt-lu-footer">
                            <span style={{ color: '#7dd3fc', fontWeight: 700 }}>{sc.ticker_call_pct != null ? `${sc.ticker_call_pct}% C` : sc.sector}</span>
                            {(sc.call_wall || sc.put_wall) && (
                              <span style={{ color: '#94a3b8' }}>CW ${sc.call_wall || '—'} · PW ${sc.put_wall || '—'}</span>
                            )}
                            {Number(sc.delta_10m_prem || 0) >= 25000 && (
                              <span className="opt-lu-vel-pill" style={{ marginLeft: 'auto' }}>
                                +{fmtPrem(sc.delta_10m_prem)}/{Math.round(sc.delta_10m_window_min || 10)}m
                              </span>
                            )}
                          </div>
                        </div>
                      );
                    })}
                  </div>
                ) : renderEmpty('Super-Confluence flags tickers firing on 2+ live options scanners simultaneously during RTH.')
              ) : liveStripMode === 'velocity_10m' ? (
                topVelocity.length > 0 ? (
                  <div className="opt-live-unusual-grid">
                    {topVelocity.map((vl, idx) => {
                      const isCallS = vl.direction === 'CALL_SURGE';
                      const isPutS = vl.direction === 'PUT_SURGE';
                      const dSp = Number(vl.delta_spot_pct || 0);
                      const winM = Math.round(Number(vl.delta_10m_window_min || 10));
                      return (
                        <div
                          key={`vel-${vl.ticker}-${idx}`}
                          role="button"
                          tabIndex={0}
                          data-testid={`live-velocity-card-${idx + 1}`}
                          className="opt-live-unusual-card"
                          style={{ borderColor: isCallS ? 'rgba(132,204,22,0.45)' : isPutS ? 'rgba(244,63,94,0.42)' : 'rgba(56,189,248,0.4)' }}
                          onClick={() => handleOpenDeepAnalytics(vl.ticker)}
                          onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') handleOpenDeepAnalytics(vl.ticker); }}
                        >
                          {renderCardHead(
                            vl,
                            idx,
                            { color: '#bef264', background: 'rgba(132,204,22,0.18)' },
                            { color: '#bef264', background: 'rgba(132,204,22,0.2)', borderColor: 'rgba(163,230,53,0.5)' },
                            'Live 10m Velocity Score'
                          )}
                          <div className="opt-lu-metrics">
                            <strong style={{ color: '#bef264' }}>+{fmtPrem(vl.delta_10m_prem)} / {winM}m</strong>
                            <span style={{ color: '#94a3b8' }}>
                              +{Number(vl.delta_10m_vol || 0).toLocaleString()} vol · ΔSpot{' '}
                              <strong style={{ color: dSp >= 0 ? '#34d399' : '#f87171' }}>
                                {dSp >= 0 ? '+' : ''}{dSp.toFixed(2)}%
                              </strong>
                            </span>
                          </div>
                          <div className="opt-lu-badges-row">
                            <span
                              className="opt-lu-mini-pill"
                              style={{
                                color: isCallS ? '#6ee7b7' : isPutS ? '#fda4af' : '#7dd3fc',
                                background: isCallS ? 'rgba(16,185,129,0.15)' : isPutS ? 'rgba(244,63,94,0.15)' : 'rgba(14,165,233,0.15)',
                                borderColor: isCallS ? 'rgba(16,185,129,0.4)' : isPutS ? 'rgba(244,63,94,0.4)' : 'rgba(14,165,233,0.4)',
                              }}
                            >
                              {vl.direction_label}
                            </span>
                            <span className="opt-lu-vel-pill">{vl.pace_label}</span>
                            {Number(vl.confluence_count || 0) >= 2 && (
                              <span className="opt-lu-conf-pill">🏆 {vl.confluence_count}×</span>
                            )}
                          </div>
                          <div className="opt-lu-footer">
                            <span style={{ color: isCallS ? '#6ee7b7' : isPutS ? '#fda4af' : '#cbd5e1', fontWeight: 700 }}>
                              {vl.delta_10m_call_pct}% ΔCalls
                            </span>
                            {vl.top_contract && (
                              <span style={{ color: '#fde68a', fontFamily: 'monospace' }}>
                                ${vl.top_contract.strike}{vl.top_contract.opt_code} ({vl.top_contract.dte}d)
                              </span>
                            )}
                            <span style={{ color: '#64748b', marginLeft: 'auto' }}>
                              {vl.has_delta_baseline ? (lvs.baseline_time_et ? `vs ${lvs.baseline_time_et}` : `${winM}m Δ`) : 'Pace'}
                            </span>
                          </div>
                        </div>
                      );
                    })}
                  </div>
                ) : renderEmpty('Last 10-Min Velocity Surge captures real ΔVol/Δ$ bursts between live RTH scans.')
              ) : liveStripMode === 'gamma' ? (
                topGamma.length > 0 ? (
                  <div className="opt-live-unusual-grid">
                    {sortLive(topGamma).map((g, idx) => {
                      const chg = g.day_change_pct != null ? Number(g.day_change_pct) : null;
                      const premVal = Number(g.short_dte_call_prem || g.est_premium || 0);
                      const premStr = premVal >= 1e6
                        ? `$${(premVal / 1e6).toFixed(2)}M`
                        : `$${Math.round(premVal / 1e3)}K`;
                      const isAsk = g.execution_side === 'ASK_SIDE';
                      const isAboveMid = g.execution_side === 'ABOVE_MID';
                      const cwBroken = Number(g.cw_dist_pct || 0) <= 0;
                      const ngVal = Number(g.net_gex || 0);
                      return (
                        <div
                          key={`gamma-${g.ticker}-${g.contract}-${idx}`}
                          role="button"
                          tabIndex={0}
                          data-testid={`live-gamma-card-${idx + 1}`}
                          className="opt-live-unusual-card opt-live-gamma-card"
                          onClick={() => handleOpenDeepAnalytics(g.ticker, 'strike_curve')}
                          onKeyDown={(e) => {
                            if (e.key === 'Enter' || e.key === ' ') handleOpenDeepAnalytics(g.ticker, 'strike_curve');
                          }}
                        >
                          <div className="opt-lu-row">
                            <div style={{ display: 'flex', alignItems: 'center', gap: '0.35rem', minWidth: 0 }}>
                              <span className="opt-lu-rank opt-lg-rank">#{idx + 1}</span>
                              <strong style={{ fontSize: '0.94rem', color: '#f8fafc' }}>{g.ticker}</strong>
                              <span style={{ fontSize: '0.73rem', color: '#cbd5e1', fontFamily: 'monospace' }}>
                                ${Number(g.spot_price || 0).toFixed(2)}
                              </span>
                              {chg != null && (
                                <span
                                  style={{
                                    fontSize: '0.66rem',
                                    fontWeight: 700,
                                    fontFamily: 'monospace',
                                    color: chg >= 0 ? '#34d399' : '#f87171',
                                  }}
                                >
                                  {chg >= 0 ? '+' : ''}{chg.toFixed(1)}%
                                </span>
                              )}
                            </div>
                            <span className="opt-lu-score opt-lg-score" title="Live Gamma Squeeze Score">
                              {Math.round(g.score || 0)}
                            </span>
                          </div>
                          {renderVelAndConfBadges(g)}

                          <div className="opt-lu-contract">
                            <span style={{ color: '#e9d5ff' }}>
                              CW ${Number(g.call_wall || 0).toFixed(g.call_wall >= 100 ? 0 : 2)}{' '}
                              <span style={{ color: cwBroken ? '#34d399' : '#fbbf24', fontSize: '0.64rem' }}>
                                {cwBroken ? `(+${Math.abs(Number(g.cw_dist_pct)).toFixed(1)}% BRK)` : `(${Number(g.cw_dist_pct).toFixed(1)}% away)`}
                              </span>
                            </span>
                            <span className="opt-lu-otm" style={{ color: '#d8b4fe', borderColor: 'rgba(168,85,247,0.4)', background: 'rgba(168,85,247,0.16)' }}>
                              ${g.strike}C ({g.dte}d)
                            </span>
                          </div>

                          <div className="opt-lu-metrics">
                            <strong style={{ color: '#fbbf24' }}>{premStr} 0-14D</strong>
                            <span style={{ color: '#94a3b8' }}>
                              ({g.short_dte_share_pct}%) · GEX{' '}
                              <strong style={{ color: ngVal >= 0 ? '#34d399' : '#fb7185' }}>
                                {ngVal >= 0 ? '+' : '-'}${Math.abs(ngVal).toFixed(1)}M
                              </strong>
                              {g.gamma_flip ? ` · GF $${Number(g.gamma_flip).toFixed(g.gamma_flip >= 100 ? 0 : 2)}` : ''}
                            </span>
                          </div>

                          <div className="opt-lu-badges-row">
                            {g.squeeze_label && (
                              <span
                                className="opt-lu-mini-pill"
                                style={{
                                  color: g.squeeze_stage === 'WALL_ROLLING_UP' ? '#fbbf24' : g.squeeze_stage === 'WALL_BREAKOUT' ? '#34d399' : g.squeeze_stage === 'FLIP_IGNITION' ? '#fda4af' : '#d8b4fe',
                                  background: g.squeeze_stage === 'WALL_ROLLING_UP' ? 'rgba(245,158,11,0.16)' : g.squeeze_stage === 'WALL_BREAKOUT' ? 'rgba(16,185,129,0.16)' : 'rgba(168,85,247,0.16)',
                                  borderColor: g.squeeze_stage === 'WALL_ROLLING_UP' ? 'rgba(245,158,11,0.42)' : g.squeeze_stage === 'WALL_BREAKOUT' ? 'rgba(16,185,129,0.42)' : 'rgba(168,85,247,0.4)',
                                }}
                              >
                                {g.squeeze_label}
                              </span>
                            )}
                            {g.wave_count >= 2 && (
                              <span
                                className="opt-lu-mini-pill"
                                style={{ color: '#6ee7b7', background: 'rgba(16,185,129,0.15)', borderColor: 'rgba(16,185,129,0.4)' }}
                                title={g.wave_timeline ? `Waves: ${g.wave_timeline}` : undefined}
                              >
                                🔁 WAVES x{g.wave_count}
                              </span>
                            )}
                          </div>

                          {g.cost_basis_label && (
                            <div className="opt-lu-drift-row">
                              <span
                                style={{
                                  color: g.cost_basis_status === 'JUST_SPOTTED'
                                    ? '#7dd3fc'
                                    : g.cost_basis_status === 'SQUEEZING'
                                      ? '#34d399'
                                      : g.cost_basis_status === 'EXTENDED'
                                        ? '#fbbf24'
                                        : g.cost_basis_status === 'AT_ENTRY'
                                          ? '#d8b4fe'
                                          : '#fb7185',
                                  fontWeight: 700,
                                }}
                              >
                                {g.cost_basis_status === 'JUST_SPOTTED'
                                  ? g.cost_basis_label
                                  : `${g.cost_basis_label} (${g.stock_drift_pct >= 0 ? '+' : ''}${Number(g.stock_drift_pct || 0).toFixed(1)}%)`}
                              </span>
                              {g.option_pnl_pct != null && (
                                <span
                                  style={{ color: g.option_pnl_pct >= 0 ? '#34d399' : '#f87171', fontWeight: 700 }}
                                  title={`Live option mark $${Number(g.option_mark ?? g.last_price ?? 0).toFixed(2)} vs session VWAP $${Number(g.vwap || 0).toFixed(2)}`}
                                >
                                  Opt {g.option_pnl_pct >= 0 ? '+' : ''}{Number(g.option_pnl_pct).toFixed(0)}%
                                </span>
                              )}
                              {g.wave_count >= 2 && g.wave_timeline && (
                                <span style={{ color: '#64748b', marginLeft: 'auto' }}>{g.wave_timeline}</span>
                              )}
                            </div>
                          )}

                          <div className="opt-lu-footer">
                            <span
                              className="opt-lu-exec"
                              style={{
                                color: isAsk ? '#6ee7b7' : isAboveMid ? '#67e8f9' : '#cbd5e1',
                                background: isAsk ? 'rgba(16,185,129,0.16)' : isAboveMid ? 'rgba(6,182,212,0.16)' : 'rgba(148,163,184,0.14)',
                                borderColor: isAsk ? 'rgba(16,185,129,0.45)' : isAboveMid ? 'rgba(6,182,212,0.4)' : 'rgba(148,163,184,0.28)',
                              }}
                            >
                              {isAsk ? '🔥 AT ASK' : isAboveMid ? '🟢 ABOVE MID' : '⚪ MID'}
                            </span>
                            <span style={{ color: '#7dd3fc', fontWeight: 700 }}>{g.ticker_call_pct}% Calls</span>
                            {g.opex_gex_pct > 0 && <span style={{ color: '#c4b5fd' }}>OpEx {Math.round(g.opex_gex_pct)}%</span>}
                            <span style={{ color: '#64748b', marginLeft: 'auto' }}>{g.last_trade_et || ''}</span>
                          </div>
                        </div>
                      );
                    })}
                  </div>
                ) : (
                  <div className="opt-live-unusual-empty">
                    <span>
                      Live gamma squeezes populate automatically on the next 4-min RTH scan when green tickers hammer or break their Call Wall on surging 0–14 DTE call volume.
                    </span>
                    <button
                      type="button"
                      className="opt-live-unusual-btn"
                      onClick={handleRthTopRefresh}
                      disabled={rthRefreshing || dumping}
                    >
                      {rthRefreshing ? 'Scanning...' : '⚡ Scan Now'}
                    </button>
                  </div>
                )
              ) : liveStripMode === 'bearish_puts' ? (
                topBearish.length > 0 ? (
                  <div className="opt-live-unusual-grid">
                    {sortLive(topBearish).map((b, idx) => {
                      const isAsk = b.execution_side === 'ASK_SIDE';
                      const pwVal = b.put_wall != null ? Number(b.put_wall) : null;
                      return (
                        <div
                          key={`bear-${b.ticker}-${b.contract}-${idx}`}
                          role="button"
                          tabIndex={0}
                          data-testid={`live-bearish-card-${idx + 1}`}
                          className="opt-live-unusual-card"
                          style={{ borderColor: 'rgba(244,63,94,0.34)' }}
                          onClick={() => handleOpenDeepAnalytics(b.ticker, 'strike_curve')}
                          onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') handleOpenDeepAnalytics(b.ticker, 'strike_curve'); }}
                        >
                          {renderCardHead(b, idx, { color: '#fda4af', background: 'rgba(244,63,94,0.16)' }, { color: '#fda4af', background: 'rgba(244,63,94,0.2)', borderColor: 'rgba(251,113,133,0.45)' }, 'Bearish Put Flow Score')}
                          <div className="opt-lu-contract">
                            <span style={{ color: '#fecdd3' }}>${b.strike}P · {String(b.expiration || '').slice(5)} ({b.dte}d)</span>
                            <span className="opt-lu-otm" style={{ color: '#fda4af', borderColor: 'rgba(244,63,94,0.35)', background: 'rgba(244,63,94,0.14)' }}>
                              {b.otm_pct >= 0 ? `${b.otm_pct}% OTM` : `${Math.abs(b.otm_pct)}% ITM`}
                            </span>
                          </div>
                          <div className="opt-lu-metrics">
                            <strong style={{ color: '#fb7185' }}>{fmtPrem(b.est_premium)}</strong>
                            <span style={{ color: '#94a3b8' }}>
                              {Number(b.today_vol || 0).toLocaleString()} vol / {Number(b.open_interest || 0).toLocaleString()} OI ({b.vol_oi_ratio}x)
                            </span>
                          </div>
                          <div className="opt-lu-badges-row">
                            <span className="opt-lu-mini-pill" style={{ color: '#fda4af', background: 'rgba(244,63,94,0.15)', borderColor: 'rgba(251,113,133,0.4)' }}>
                              {b.breakdown_label || '🩸 PUT SWEEP'}
                            </span>
                            {pwVal != null && pwVal > 0 && (
                              <span className="opt-lu-mini-pill" style={{ color: Number(b.pw_dist_pct || 0) <= 0 ? '#fb7185' : '#cbd5e1', background: 'rgba(15,23,42,0.7)', borderColor: 'rgba(148,163,184,0.3)' }}>
                                PW ${pwVal.toFixed(pwVal >= 100 ? 0 : 2)} ({Number(b.pw_dist_pct || 0) <= 0 ? 'BRK' : `${Number(b.pw_dist_pct).toFixed(1)}%`})
                              </span>
                            )}
                            {b.option_pnl_pct != null && (
                              <span className="opt-lu-mini-pill" style={{ color: b.option_pnl_pct >= 0 ? '#34d399' : '#f87171', background: 'rgba(15,23,42,0.7)', borderColor: 'rgba(148,163,184,0.28)' }}>
                                Opt {b.option_pnl_pct >= 0 ? '+' : ''}{Number(b.option_pnl_pct).toFixed(0)}%
                              </span>
                            )}
                          </div>
                          <div className="opt-lu-footer">
                            <span className="opt-lu-exec" style={{ color: isAsk ? '#fda4af' : '#cbd5e1', background: isAsk ? 'rgba(244,63,94,0.16)' : 'rgba(148,163,184,0.14)', borderColor: isAsk ? 'rgba(251,113,133,0.45)' : 'rgba(148,163,184,0.28)' }}>
                              {isAsk ? '🩸 AT ASK' : b.execution_side === 'ABOVE_MID' ? '🟠 ABOVE MID' : '⚪ MID'}
                            </span>
                            <span style={{ color: '#fda4af', fontWeight: 700 }}>{b.ticker_put_pct}% Puts</span>
                            <span style={{ color: '#64748b', marginLeft: 'auto' }}>{b.last_trade_et || ''}</span>
                          </div>
                        </div>
                      );
                    })}
                  </div>
                ) : renderEmpty('Live bearish put sweeps populate during RTH when aggressive ask/above-mid put flow prints on put-dominated chains.')
              ) : liveStripMode === 'put_sellers' ? (
                topPutSellers.length > 0 ? (
                  <div className="opt-live-unusual-grid">
                    {sortLive(topPutSellers).map((p, idx) => (
                      <div
                        key={`ps-${p.ticker}-${p.contract}-${idx}`}
                        role="button"
                        tabIndex={0}
                        data-testid={`live-put-seller-card-${idx + 1}`}
                        className="opt-live-unusual-card"
                        style={{ borderColor: 'rgba(6,182,212,0.34)' }}
                        onClick={() => handleOpenDeepAnalytics(p.ticker, 'strike_curve')}
                        onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') handleOpenDeepAnalytics(p.ticker, 'strike_curve'); }}
                      >
                        {renderCardHead(p, idx, { color: '#67e8f9', background: 'rgba(6,182,212,0.16)' }, { color: '#67e8f9', background: 'rgba(6,182,212,0.2)', borderColor: 'rgba(34,211,238,0.45)' }, 'Bullish Put Seller Score')}
                        <div className="opt-lu-contract">
                          <span style={{ color: '#cffafe' }}>SOLD ${p.strike}P · {String(p.expiration || '').slice(5)} ({p.dte}d)</span>
                          <span className="opt-lu-otm" style={{ color: '#67e8f9', borderColor: 'rgba(6,182,212,0.35)', background: 'rgba(6,182,212,0.14)' }}>
                            BE ${Number(p.breakeven || 0).toFixed(2)}
                          </span>
                        </div>
                        <div className="opt-lu-metrics">
                          <strong style={{ color: '#22d3ee' }}>{fmtPrem(p.est_premium)}</strong>
                          <span style={{ color: '#94a3b8' }}>
                            {Number(p.today_vol || 0).toLocaleString()} vol / {Number(p.open_interest || 0).toLocaleString()} OI ({p.vol_oi_ratio}x)
                          </span>
                        </div>
                        <div className="opt-lu-badges-row">
                          <span className="opt-lu-mini-pill" style={{ color: '#67e8f9', background: 'rgba(6,182,212,0.15)', borderColor: 'rgba(34,211,238,0.4)' }}>
                            {p.floor_label || '🏦 BULLISH PUT WRITE'}
                          </span>
                          <span className="opt-lu-mini-pill" style={{ color: '#cbd5e1', background: 'rgba(15,23,42,0.7)', borderColor: 'rgba(148,163,184,0.3)' }}>
                            {Number(p.dist_to_floor_pct || 0).toFixed(1)}% cushion
                          </span>
                        </div>
                        <div className="opt-lu-footer">
                          <span className="opt-lu-exec" style={{ color: '#67e8f9', background: 'rgba(6,182,212,0.16)', borderColor: 'rgba(34,211,238,0.45)' }}>
                            🏦 SOLD AT BID
                          </span>
                          {p.put_wall > 0 && <span style={{ color: '#7dd3fc', fontWeight: 700 }}>PW ${Number(p.put_wall).toFixed(p.put_wall >= 100 ? 0 : 2)}</span>}
                          <span style={{ color: '#64748b', marginLeft: 'auto' }}>{p.last_trade_et || ''}</span>
                        </div>
                      </div>
                    ))}
                  </div>
                ) : renderEmpty('Smart-money put sellers (bid-side OTM puts building bullish floors) populate automatically during RTH.')
              ) : liveStripMode === 'stealth' ? (
                topStealth.length > 0 ? (
                  <div className="opt-live-unusual-grid">
                    {sortLive(topStealth).map((s, idx) => {
                      const isBull = s.direction === 'BULLISH';
                      return (
                        <div
                          key={`st-${s.ticker}-${s.contract}-${idx}`}
                          role="button"
                          tabIndex={0}
                          data-testid={`live-stealth-card-${idx + 1}`}
                          className="opt-live-unusual-card"
                          style={{ borderColor: 'rgba(245,158,11,0.34)' }}
                          onClick={() => handleOpenDeepAnalytics(s.ticker)}
                          onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') handleOpenDeepAnalytics(s.ticker); }}
                        >
                          {renderCardHead(s, idx, { color: '#fcd34d', background: 'rgba(245,158,11,0.16)' }, { color: '#fcd34d', background: 'rgba(245,158,11,0.2)', borderColor: 'rgba(251,191,36,0.45)' }, 'Stealth Accumulation Score')}
                          <div className="opt-lu-contract">
                            <span style={{ color: '#fef3c7' }}>${s.strike}{s.opt_code} · {String(s.expiration || '').slice(5)} ({s.dte}d)</span>
                            <span className="opt-lu-otm" style={{ color: isBull ? '#6ee7b7' : '#fda4af', borderColor: isBull ? 'rgba(16,185,129,0.4)' : 'rgba(244,63,94,0.4)', background: isBull ? 'rgba(16,185,129,0.14)' : 'rgba(244,63,94,0.14)' }}>
                              {isBull ? 'BULLISH' : 'BEARISH'}
                            </span>
                          </div>
                          <div className="opt-lu-metrics">
                            <strong style={{ color: '#fbbf24' }}>{fmtPrem(s.est_premium)}</strong>
                            <span style={{ color: '#94a3b8' }}>
                              {Number(s.today_vol || 0).toLocaleString()} vol / {Number(s.open_interest || 0).toLocaleString()} OI ({s.vol_oi_ratio}x)
                            </span>
                          </div>
                          <div className="opt-lu-badges-row">
                            <span className="opt-lu-mini-pill" style={{ color: '#fcd34d', background: 'rgba(245,158,11,0.15)', borderColor: 'rgba(251,191,36,0.4)' }}>
                              {s.coil_label || '🤫 STEALTH LOAD'}
                            </span>
                            {s.wave_count >= 2 && (
                              <span className="opt-lu-mini-pill" style={{ color: '#6ee7b7', background: 'rgba(16,185,129,0.15)', borderColor: 'rgba(16,185,129,0.4)' }}>
                                🔁 WAVES x{s.wave_count}
                              </span>
                            )}
                            {s.option_pnl_pct != null && (
                              <span className="opt-lu-mini-pill" style={{ color: s.option_pnl_pct >= 0 ? '#34d399' : '#f87171', background: 'rgba(15,23,42,0.7)', borderColor: 'rgba(148,163,184,0.28)' }}>
                                Opt {s.option_pnl_pct >= 0 ? '+' : ''}{Number(s.option_pnl_pct).toFixed(0)}%
                              </span>
                            )}
                          </div>
                          <div className="opt-lu-footer">
                            <span className="opt-lu-exec" style={{ color: s.execution_side === 'ASK_SIDE' ? '#fcd34d' : '#cbd5e1', background: 'rgba(245,158,11,0.14)', borderColor: 'rgba(251,191,36,0.38)' }}>
                              {s.execution_side === 'ASK_SIDE' ? '🔥 AT ASK' : '🟢 ABOVE MID'}
                            </span>
                            <span style={{ color: '#cbd5e1', fontWeight: 700 }}>{isBull ? `${s.ticker_call_pct}% C` : `${s.ticker_put_pct}% P`}</span>
                            <span style={{ color: '#64748b', marginLeft: 'auto' }}>{s.last_trade_et || ''}</span>
                          </div>
                        </div>
                      );
                    })}
                  </div>
                ) : renderEmpty('Stealth accumulation flags flat stocks (|day%| ≤ 1.25%) absorbing heavy ask-side options sweeps before a breakout.')
              ) : liveStripMode === 'iv_surge' ? (
                topIvSurge.length > 0 ? (
                  <div className="opt-live-unusual-grid">
                    {sortLive(topIvSurge).map((v, idx) => (
                      <div
                        key={`iv-${v.ticker}-${idx}`}
                        role="button"
                        tabIndex={0}
                        data-testid={`live-iv-card-${idx + 1}`}
                        className="opt-live-unusual-card"
                        style={{ borderColor: 'rgba(249,115,22,0.36)' }}
                        onClick={() => handleOpenDeepAnalytics(v.ticker, 'term_structure')}
                        onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') handleOpenDeepAnalytics(v.ticker, 'term_structure'); }}
                      >
                        {renderCardHead(v, idx, { color: '#fdba74', background: 'rgba(249,115,22,0.16)' }, { color: '#fdba74', background: 'rgba(249,115,22,0.2)', borderColor: 'rgba(251,146,60,0.45)' }, 'IV Surge Score')}
                        <div className="opt-lu-contract">
                          <span style={{ color: '#ffedd5' }}>
                            IV {Number(v.iv_base_pct || 0).toFixed(1)}% → <strong>{Number(v.iv_now_pct || 0).toFixed(1)}%</strong>
                          </span>
                          <span className="opt-lu-otm" style={{ color: '#fdba74', borderColor: 'rgba(249,115,22,0.4)', background: 'rgba(249,115,22,0.15)' }}>
                            +{Number(v.iv_chg_pts || 0).toFixed(1)} pts
                          </span>
                        </div>
                        <div className="opt-lu-metrics">
                          <strong style={{ color: '#fb923c' }}>+{Number(v.iv_rel_pct || 0).toFixed(1)}% rel</strong>
                          <span style={{ color: '#94a3b8' }}>
                            {Number(v.ticker_today_vol || 0).toLocaleString()} vol · {v.ticker_call_pct}% Calls
                          </span>
                        </div>
                        <div className="opt-lu-badges-row">
                          <span className="opt-lu-mini-pill" style={{ color: '#fdba74', background: 'rgba(249,115,22,0.15)', borderColor: 'rgba(251,146,60,0.4)' }}>
                            {v.iv_label || '⚡ IV BIDDING UP'}
                          </span>
                          {v.backwardation && (
                            <span className="opt-lu-mini-pill" style={{ color: '#fda4af', background: 'rgba(244,63,94,0.15)', borderColor: 'rgba(251,113,133,0.4)' }}>
                              ⚠️ INVERTED TERM
                            </span>
                          )}
                        </div>
                        <div className="opt-lu-footer">
                          {v.top_contract ? (
                            <span style={{ color: '#fde68a', fontWeight: 700, fontFamily: 'monospace' }}>
                              Top ${v.top_contract.strike}{v.top_contract.opt_code} ({v.top_contract.dte}d) · {fmtPrem(v.top_contract.est_premium)}
                            </span>
                          ) : <span style={{ color: '#64748b' }}>ATM 30D IV jump</span>}
                          <span style={{ color: '#64748b', marginLeft: 'auto' }}>{v.sector || ''}</span>
                        </div>
                      </div>
                    ))}
                  </div>
                ) : renderEmpty('No stocks currently show an intraday 30D ATM IV surge ≥ +3 pts (+8% relative) vs prior session.')
              ) : liveStripMode === 'flip_pins' ? (
                topFlipPins.length > 0 ? (
                  <div className="opt-live-unusual-grid">
                    {sortLive(topFlipPins).map((fp, idx) => {
                      const isFlip = String(fp.event_type || '').startsWith('FLIP');
                      const isBear = fp.event_type === 'FLIP_BEAR';
                      const badgeColor = isBear ? '#fda4af' : fp.event_type === 'FLIP_BULL' ? '#6ee7b7' : '#93c5fd';
                      const ngVal = Number(fp.net_gex || 0);
                      return (
                        <div
                          key={`fp-${fp.ticker}-${idx}`}
                          role="button"
                          tabIndex={0}
                          data-testid={`live-flip-pin-card-${idx + 1}`}
                          className="opt-live-unusual-card"
                          style={{ borderColor: isBear ? 'rgba(244,63,94,0.36)' : 'rgba(59,130,246,0.36)' }}
                          onClick={() => handleOpenDeepAnalytics(fp.ticker, 'strike_curve')}
                          onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') handleOpenDeepAnalytics(fp.ticker, 'strike_curve'); }}
                        >
                          {renderCardHead(fp, idx, { color: '#93c5fd', background: 'rgba(59,130,246,0.16)' }, { color: '#93c5fd', background: 'rgba(59,130,246,0.2)', borderColor: 'rgba(96,165,250,0.45)' }, 'Flip/Pin Proximity Score')}
                          <div className="opt-lu-contract">
                            <span style={{ color: '#dbeafe' }}>
                              Level ${Number(fp.key_level || 0).toFixed(fp.key_level >= 100 ? 0 : 2)}
                            </span>
                            <span className="opt-lu-otm" style={{ color: badgeColor, borderColor: 'rgba(96,165,250,0.4)', background: 'rgba(59,130,246,0.14)' }}>
                              {Number(fp.dist_pct || 0) >= 0 ? '+' : ''}{Number(fp.dist_pct || 0).toFixed(2)}%
                            </span>
                          </div>
                          <div className="opt-lu-metrics">
                            <strong style={{ color: ngVal >= 0 ? '#34d399' : '#fb7185' }}>
                              GEX {ngVal >= 0 ? '+' : '-'}${Math.abs(ngVal).toFixed(1)}M
                            </strong>
                            <span style={{ color: '#94a3b8' }}>
                              {fp.opex_gex_pct > 0 ? `OpEx ${Math.round(fp.opex_gex_pct)}% · ` : ''}{Number(fp.ticker_today_vol || 0).toLocaleString()} vol
                            </span>
                          </div>
                          <div className="opt-lu-badges-row">
                            <span className="opt-lu-mini-pill" style={{ color: badgeColor, background: isBear ? 'rgba(244,63,94,0.15)' : isFlip ? 'rgba(16,185,129,0.15)' : 'rgba(59,130,246,0.15)', borderColor: isBear ? 'rgba(251,113,133,0.4)' : 'rgba(96,165,250,0.4)' }}>
                              {fp.event_label}
                            </span>
                            {fp.gamma_flip > 0 && (
                              <span className="opt-lu-mini-pill" style={{ color: '#cbd5e1', background: 'rgba(15,23,42,0.7)', borderColor: 'rgba(148,163,184,0.28)' }}>
                                GF ${Number(fp.gamma_flip).toFixed(fp.gamma_flip >= 100 ? 0 : 2)}
                              </span>
                            )}
                          </div>
                          <div className="opt-lu-footer">
                            <span style={{ color: '#94a3b8' }}>CW ${fp.call_wall || '—'} · PW ${fp.put_wall || '—'}</span>
                            <span style={{ color: '#7dd3fc', fontWeight: 700, marginLeft: 'auto' }}>{fp.ticker_call_pct}% C</span>
                          </div>
                        </div>
                      );
                    })}
                  </div>
                ) : renderEmpty('No tickers currently crossing Gamma Flip or pinned within 0.65% of Call/Put Wall or Max Pain.')
              ) : liveStripMode === 'call_writers' ? (
                topCallWriters.length > 0 ? (
                  <div className="opt-live-unusual-grid">
                    {sortLive(topCallWriters).map((c, idx) => (
                      <div
                        key={`cw-${c.ticker}-${c.contract}-${idx}`}
                        role="button"
                        tabIndex={0}
                        data-testid={`live-call-writer-card-${idx + 1}`}
                        className="opt-live-unusual-card"
                        style={{ borderColor: 'rgba(236,72,153,0.34)' }}
                        onClick={() => handleOpenDeepAnalytics(c.ticker, 'strike_curve')}
                        onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') handleOpenDeepAnalytics(c.ticker, 'strike_curve'); }}
                      >
                        {renderCardHead(c, idx, { color: '#f9a8d4', background: 'rgba(236,72,153,0.16)' }, { color: '#f9a8d4', background: 'rgba(236,72,153,0.2)', borderColor: 'rgba(244,114,182,0.45)' }, 'Call Writer / Cap Score')}
                        <div className="opt-lu-contract">
                          <span style={{ color: '#fce7f3' }}>SOLD ${c.strike}C · {String(c.expiration || '').slice(5)} ({c.dte}d)</span>
                          <span className="opt-lu-otm" style={{ color: '#f9a8d4', borderColor: 'rgba(236,72,153,0.38)', background: 'rgba(236,72,153,0.14)' }}>
                            +{c.otm_pct}% OTM
                          </span>
                        </div>
                        <div className="opt-lu-metrics">
                          <strong style={{ color: '#f472b6' }}>{fmtPrem(c.est_premium)}</strong>
                          <span style={{ color: '#94a3b8' }}>
                            {Number(c.today_vol || 0).toLocaleString()} vol / {Number(c.open_interest || 0).toLocaleString()} OI ({c.vol_oi_ratio}x)
                          </span>
                        </div>
                        <div className="opt-lu-badges-row">
                          <span className="opt-lu-mini-pill" style={{ color: '#f9a8d4', background: 'rgba(236,72,153,0.15)', borderColor: 'rgba(244,114,182,0.4)' }}>
                            {c.cap_label || '📉 CALL OVERWRITE'}
                          </span>
                          {c.call_wall > 0 && (
                            <span className="opt-lu-mini-pill" style={{ color: '#cbd5e1', background: 'rgba(15,23,42,0.7)', borderColor: 'rgba(148,163,184,0.3)' }}>
                              CW ${Number(c.call_wall).toFixed(c.call_wall >= 100 ? 0 : 2)}
                            </span>
                          )}
                        </div>
                        <div className="opt-lu-footer">
                          <span className="opt-lu-exec" style={{ color: '#f9a8d4', background: 'rgba(236,72,153,0.16)', borderColor: 'rgba(244,114,182,0.45)' }}>
                            ⚠️ SOLD AT BID
                          </span>
                          <span style={{ color: '#7dd3fc', fontWeight: 700 }}>{c.ticker_call_pct}% Calls</span>
                          <span style={{ color: '#64748b', marginLeft: 'auto' }}>{c.last_trade_et || ''}</span>
                        </div>
                      </div>
                    ))}
                  </div>
                ) : renderEmpty('Upside cap / call writers (heavy bid-side OTM calls into strength) populate automatically during RTH.')
              ) : liveStripMode === 'sector_flow' ? (
                sectorList.length > 0 ? (
                  <div>
                    <div className="opt-live-sector-kpis">
                      <div className="opt-live-sector-kpi">
                        <span style={{ fontSize: '0.62rem', color: '#94a3b8', fontWeight: 700 }}>LIVE CALL FLOW</span>
                        <strong style={{ fontSize: '0.95rem', color: '#34d399', fontFamily: 'monospace' }}>{fmtPrem(lsr.total_call_prem)}</strong>
                      </div>
                      <div className="opt-live-sector-kpi">
                        <span style={{ fontSize: '0.62rem', color: '#94a3b8', fontWeight: 700 }}>LIVE PUT FLOW</span>
                        <strong style={{ fontSize: '0.95rem', color: '#fb7185', fontFamily: 'monospace' }}>{fmtPrem(lsr.total_put_prem)}</strong>
                      </div>
                      <div className="opt-live-sector-kpi">
                        <span style={{ fontSize: '0.62rem', color: '#94a3b8', fontWeight: 700 }}>NET MARKET FLOW</span>
                        <strong style={{ fontSize: '0.95rem', color: Number(lsr.net_prem || 0) >= 0 ? '#34d399' : '#fb7185', fontFamily: 'monospace' }}>
                          {Number(lsr.net_prem || 0) >= 0 ? '+' : ''}{fmtPrem(lsr.net_prem)}
                        </strong>
                      </div>
                    </div>
                    <div className="opt-live-sector-grid">
                      {(() => {
                        const maxAbs = Math.max(1, ...sectorList.map((s) => Math.abs(Number(s.net_prem || 0))));
                        return sectorList.map((sec) => {
                          const net = Number(sec.net_prem || 0);
                          const pos = net >= 0;
                          const pctW = Math.min(50, (Math.abs(net) / maxAbs) * 50);
                          return (
                            <div key={sec.sector} className="opt-live-sector-row" data-testid={`live-sector-row-${sec.sector.replace(/[^a-zA-Z0-9]+/g, '_')}`}>
                              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 6 }}>
                                <strong style={{ fontSize: '0.75rem', color: '#e2e8f0' }}>{sec.sector}</strong>
                                <span style={{ fontSize: '0.74rem', fontWeight: 800, fontFamily: 'monospace', color: pos ? '#34d399' : '#fb7185' }}>
                                  {pos ? '+' : ''}{fmtPrem(net)}
                                </span>
                              </div>
                              <div className="opt-live-sector-bar-track">
                                <div className="opt-live-sector-bar-center" />
                                <div
                                  className="opt-live-sector-bar-fill"
                                  style={{
                                    left: pos ? '50%' : `${50 - pctW}%`,
                                    width: `${pctW}%`,
                                    background: pos ? 'linear-gradient(90deg,#059669,#34d399)' : 'linear-gradient(90deg,#fb7185,#e11d48)',
                                  }}
                                />
                              </div>
                              <div style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: '0.64rem', color: '#94a3b8', fontFamily: 'monospace' }}>
                                <span style={{ color: sec.call_pct >= 55 ? '#6ee7b7' : sec.call_pct <= 45 ? '#fda4af' : '#cbd5e1' }}>{sec.call_pct}% C</span>
                                <span>{sec.bull_tickers}B/{sec.bear_tickers}S</span>
                                {sec.top_ticker && (
                                  <button
                                    type="button"
                                    className="opt-live-sector-leader-btn"
                                    style={{ marginLeft: 'auto' }}
                                    onClick={() => handleOpenDeepAnalytics(sec.top_ticker)}
                                  >
                                    {sec.top_ticker} {Number(sec.top_ticker_net || 0) >= 0 ? '+' : ''}{fmtPrem(sec.top_ticker_net)}
                                  </button>
                                )}
                              </div>
                            </div>
                          );
                        });
                      })()}
                    </div>
                    {divList.length > 0 && (
                      <>
                        <div style={{ fontSize: '0.68rem', fontWeight: 800, color: '#cbd5e1', marginTop: '0.7rem', letterSpacing: '0.04em' }}>
                          PRICE vs LIVE FLOW DIVERGENCES ({divList.length})
                        </div>
                        <div className="opt-live-div-grid">
                          {divList.map((dv, idx) => {
                            const isBullDiv = dv.div_type === 'BULLISH_DIV';
                            return (
                              <div
                                key={`div-${dv.ticker}-${idx}`}
                                role="button"
                                tabIndex={0}
                                className="opt-live-sector-row"
                                style={{ cursor: 'pointer', borderColor: isBullDiv ? 'rgba(16,185,129,0.38)' : 'rgba(244,63,94,0.38)' }}
                                onClick={() => handleOpenDeepAnalytics(dv.ticker)}
                                onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') handleOpenDeepAnalytics(dv.ticker); }}
                              >
                                <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                                  <strong style={{ fontSize: '0.82rem', color: '#f8fafc' }}>{dv.ticker}</strong>
                                  <span style={{ fontSize: '0.67rem', fontFamily: 'monospace', fontWeight: 700, color: Number(dv.day_change_pct || 0) >= 0 ? '#34d399' : '#f87171' }}>
                                    {Number(dv.day_change_pct || 0) >= 0 ? '+' : ''}{Number(dv.day_change_pct || 0).toFixed(1)}%
                                  </span>
                                  <span style={{ marginLeft: 'auto', fontSize: '0.63rem', fontWeight: 700, color: isBullDiv ? '#6ee7b7' : '#fda4af' }}>
                                    {isBullDiv ? `${dv.ticker_call_pct}% Calls` : `${dv.ticker_put_pct}% Puts`}
                                  </span>
                                </div>
                                <div style={{ fontSize: '0.64rem', color: isBullDiv ? '#34d399' : '#fb7185', fontWeight: 700 }}>
                                  {dv.div_label} · {fmtPrem(isBullDiv ? dv.call_prem : dv.put_prem)}
                                </div>
                              </div>
                            );
                          })}
                        </div>
                      </>
                    )}
                  </div>
                ) : renderEmpty('Live sector money-flow leaderboard populates automatically on the next RTH scan.')
              ) : topUnusual.length > 0 ? (
                <div className="opt-live-unusual-grid">
                  {sortLive(topUnusual).map((u, idx) => {
                    const chg = u.day_change_pct != null ? Number(u.day_change_pct) : null;
                    const premStr = u.est_premium >= 1e6
                      ? `$${(u.est_premium / 1e6).toFixed(2)}M`
                      : `$${Math.round((u.est_premium || 0) / 1e3)}K`;
                    const isAsk = u.execution_side === 'ASK_SIDE';
                    const isAboveMid = u.execution_side === 'ABOVE_MID';
                    return (
                      <div
                        key={`${u.ticker}-${u.contract}-${idx}`}
                        role="button"
                        tabIndex={0}
                        data-testid={`live-unusual-card-${idx + 1}`}
                        className="opt-live-unusual-card"
                        onClick={() => handleOpenDeepAnalytics(u.ticker)}
                        onKeyDown={(e) => {
                          if (e.key === 'Enter' || e.key === ' ') handleOpenDeepAnalytics(u.ticker);
                        }}
                      >
                        <div className="opt-lu-row">
                          <div style={{ display: 'flex', alignItems: 'center', gap: '0.35rem', minWidth: 0 }}>
                            <span className="opt-lu-rank">#{idx + 1}</span>
                            <strong style={{ fontSize: '0.94rem', color: '#f8fafc' }}>{u.ticker}</strong>
                            <span style={{ fontSize: '0.73rem', color: '#cbd5e1', fontFamily: 'monospace' }}>
                              ${Number(u.spot_price || 0).toFixed(2)}
                            </span>
                            {chg != null && (
                              <span
                                style={{
                                  fontSize: '0.66rem',
                                  fontWeight: 700,
                                  fontFamily: 'monospace',
                                  color: chg >= 0 ? '#34d399' : '#f87171',
                                }}
                              >
                                {chg >= 0 ? '+' : ''}{chg.toFixed(1)}%
                              </span>
                            )}
                          </div>
                          <span className="opt-lu-score" title="Bullish Flow Conviction Score">
                            {Math.round(u.score || 0)}
                          </span>
                        </div>
                        {renderVelAndConfBadges(u)}

                        <div className="opt-lu-contract">
                          <span>
                            ${u.strike}C · {String(u.expiration || '').slice(5)} ({u.dte}d)
                          </span>
                          <span className="opt-lu-otm">
                            {u.otm_pct >= 0 ? '+' : ''}{u.otm_pct}% {u.otm_pct >= 0 ? 'OTM' : 'ITM'}
                          </span>
                        </div>

                        <div className="opt-lu-metrics">
                          <strong style={{ color: '#34d399' }}>{premStr}</strong>
                          <span style={{ color: '#94a3b8' }}>
                            {Number(u.today_vol || 0).toLocaleString()} vol / {Number(u.open_interest || 0).toLocaleString()} OI ({u.vol_oi_ratio}x)
                          </span>
                        </div>

                        <div className="opt-lu-badges-row">
                          {u.campaign_label && (
                            <span
                              className="opt-lu-mini-pill"
                              style={{
                                color: u.campaign_type === 'STRIKE_LADDER' ? '#fbbf24' : u.campaign_type === 'REPEAT_RELOAD' ? '#6ee7b7' : '#cbd5e1',
                                background: u.campaign_type === 'STRIKE_LADDER' ? 'rgba(245,158,11,0.14)' : u.campaign_type === 'REPEAT_RELOAD' ? 'rgba(16,185,129,0.16)' : 'rgba(148,163,184,0.12)',
                                borderColor: u.campaign_type === 'STRIKE_LADDER' ? 'rgba(245,158,11,0.38)' : u.campaign_type === 'REPEAT_RELOAD' ? 'rgba(16,185,129,0.4)' : 'rgba(148,163,184,0.25)',
                              }}
                              title={u.wave_timeline ? `Waves: ${u.wave_timeline}` : 'Intraday campaign'}
                            >
                              {u.campaign_label}
                            </span>
                          )}
                          {u.reaction_label && (
                            <span
                              className="opt-lu-mini-pill"
                              style={{
                                color: u.reaction_state === 'IGNITION' ? '#34d399' : u.reaction_state === 'STEALTH_COIL' ? '#67e8f9' : u.reaction_state === 'HEDGE_TRAP' ? '#fda4af' : '#a7f3d0',
                                background: u.reaction_state === 'HEDGE_TRAP' ? 'rgba(244,63,94,0.15)' : u.reaction_state === 'STEALTH_COIL' ? 'rgba(6,182,212,0.15)' : 'rgba(16,185,129,0.13)',
                                borderColor: u.reaction_state === 'HEDGE_TRAP' ? 'rgba(244,63,94,0.38)' : u.reaction_state === 'STEALTH_COIL' ? 'rgba(6,182,212,0.38)' : 'rgba(16,185,129,0.35)',
                              }}
                            >
                              {u.reaction_label}
                            </span>
                          )}
                        </div>

                        {u.cost_basis_label && (
                          <div className="opt-lu-drift-row">
                            <span
                              style={{
                                color:
                                  u.cost_basis_status === 'JUST_SPOTTED'
                                    ? '#7dd3fc'
                                    : u.cost_basis_status === 'AT_WHALE_COST'
                                      ? '#67e8f9'
                                      : u.cost_basis_status === 'CONFIRMING'
                                        ? '#34d399'
                                        : u.cost_basis_status === 'EXTENDED'
                                          ? '#fbbf24'
                                          : '#f87171',
                                fontWeight: 700,
                              }}
                            >
                              {u.cost_basis_status === 'JUST_SPOTTED'
                                ? u.cost_basis_label
                                : `${u.cost_basis_label} (${u.stock_drift_pct >= 0 ? '+' : ''}${Number(u.stock_drift_pct || 0).toFixed(1)}%)`}
                            </span>
                            {u.option_pnl_pct != null && (
                              <span
                                style={{ color: u.option_pnl_pct >= 0 ? '#34d399' : '#f87171', fontWeight: 700 }}
                                title={`Live option mark $${Number(u.option_mark ?? u.last_price ?? 0).toFixed(2)} vs session VWAP $${Number(u.vwap || 0).toFixed(2)}`}
                              >
                                Opt {u.option_pnl_pct >= 0 ? '+' : ''}{Number(u.option_pnl_pct).toFixed(0)}%
                              </span>
                            )}
                            {u.wave_count >= 2 && u.wave_timeline && (
                              <span style={{ color: '#64748b', marginLeft: 'auto' }}>{u.wave_timeline}</span>
                            )}
                          </div>
                        )}

                        {(u.repeat_sweep_days >= 2 || u.flow_track_record?.label) && (
                          <div className="opt-lu-track">
                            {u.repeat_sweep_days >= 2 && (
                              <span style={{ color: '#c4b5fd', fontWeight: 700 }}>
                                💎 {u.repeat_sweep_days}D Repeat
                              </span>
                            )}
                            {u.flow_track_record?.label && (
                              <span style={{ color: (u.flow_track_record.win_rate_5d_pct || 0) >= 55 ? '#34d399' : '#fbbf24', marginLeft: 'auto' }}>
                                {u.flow_track_record.label}
                              </span>
                            )}
                          </div>
                        )}

                        <div className="opt-lu-footer">
                          <span
                            className="opt-lu-exec"
                            style={{
                              color: isAsk ? '#6ee7b7' : isAboveMid ? '#67e8f9' : '#cbd5e1',
                              background: isAsk ? 'rgba(16,185,129,0.16)' : isAboveMid ? 'rgba(6,182,212,0.16)' : 'rgba(148,163,184,0.14)',
                              borderColor: isAsk ? 'rgba(16,185,129,0.45)' : isAboveMid ? 'rgba(6,182,212,0.4)' : 'rgba(148,163,184,0.28)',
                            }}
                          >
                            {isAsk ? '🔥 AT ASK' : isAboveMid ? '🟢 ABOVE MID' : '⚪ MID'}
                          </span>
                          <span style={{ color: '#7dd3fc', fontWeight: 700 }}>{u.ticker_call_pct}% Calls</span>
                          <span style={{ color: '#64748b', marginLeft: 'auto' }}>
                            {u.last_trade_et || ''}
                            {u.extra_unusual_calls > 0 ? ` +${u.extra_unusual_calls}` : ''}
                          </span>
                        </div>
                      </div>
                    );
                  })}
                </div>
              ) : (
                <div className="opt-live-unusual-empty">
                  <span>
                    Live RTH unusual calls populate automatically as soon as directional call sweeps (Vol/OI ≥ 1.25x or high-pace premium since 9:30 AM ET) print.
                  </span>
                  <button
                    type="button"
                    className="opt-live-unusual-btn"
                    onClick={handleRthTopRefresh}
                    disabled={rthRefreshing || dumping}
                  >
                    {rthRefreshing ? 'Scanning...' : '⚡ Scan Now'}
                  </button>
                </div>
              )
            )}
          </div>
        );
      })()}

      {/* PHASE 2: 30-DAY POST-FLOW PERFORMANCE LEDGER */}
      {data?.post_flow_ledger?.cohorts?.length > 0 && (() => {
        const pfl = data.post_flow_ledger;
        const outcomes = Array.isArray(pfl.recent_outcomes) ? pfl.recent_outcomes : [];
        return (
          <div className="opt-ledger-panel" data-testid="post-flow-ledger-panel">
            <div className="opt-live-unusual-header">
              <div style={{ display: 'flex', alignItems: 'center', gap: '0.55rem', flexWrap: 'wrap' }}>
                <strong style={{ fontSize: '0.82rem', color: '#f8fafc' }}>
                  📈 What Happened After Flow? — 30-Day Post-Flow Scorecard
                </strong>
                <span style={{ fontSize: '0.66rem', color: '#94a3b8', fontFamily: 'monospace' }}>
                  {pfl.total_events_analyzed || 0} bullish call sweeps · {pfl.matured_events || 0} matured
                </span>
              </div>
              {outcomes.length > 0 && (
                <button
                  type="button"
                  data-testid="toggle-ledger-outcomes-btn"
                  className="opt-live-unusual-btn"
                  onClick={() => setShowLedgerOutcomes((v) => !v)}
                >
                  {showLedgerOutcomes ? '▲ Hide Recent Outcomes' : `▼ View Recent Post-Flow Outcomes (${outcomes.length})`}
                </button>
              )}
            </div>

            <div className="opt-ledger-cohorts">
              {pfl.cohorts.map((c) => (
                <div
                  key={c.key}
                  className="opt-ledger-cohort-card"
                  style={{ borderLeftColor: c.color || '#38bdf8' }}
                >
                  <div className="opt-ledger-cohort-head">
                    <span style={{ color: c.color || '#38bdf8', fontWeight: 800 }}>{c.title}</span>
                    <span style={{ color: '#64748b' }}>n={c.count}</span>
                  </div>
                  <div className="opt-ledger-cohort-stats">
                    <span>
                      5D Win:{' '}
                      <strong style={{ color: (c.win_rate_5d_pct ?? 0) >= 55 ? '#34d399' : '#e2e8f0' }}>
                        {c.win_rate_5d_pct != null ? `${c.win_rate_5d_pct}%` : '—'}
                      </strong>
                    </span>
                    <span>
                      Avg 5D:{' '}
                      <strong style={{ color: (c.avg_ret_5d ?? 0) >= 0 ? '#34d399' : '#f87171' }}>
                        {c.avg_ret_5d != null ? `${c.avg_ret_5d >= 0 ? '+' : ''}${c.avg_ret_5d}%` : '—'}
                      </strong>
                    </span>
                    <span>
                      MFE:{' '}
                      <strong style={{ color: '#67e8f9' }}>
                        {c.avg_mfe_5d != null ? `+${c.avg_mfe_5d}%` : '—'}
                      </strong>
                    </span>
                    <span>
                      MAE:{' '}
                      <strong style={{ color: '#fda4af' }}>
                        {c.avg_mae_5d != null ? `${c.avg_mae_5d}%` : '—'}
                      </strong>
                    </span>
                  </div>
                </div>
              ))}
            </div>

            {showLedgerOutcomes && outcomes.length > 0 && (
              <div style={{ overflowX: 'auto', marginTop: '0.55rem' }}>
                <table className="opt-ledger-table" data-testid="post-flow-outcomes-table">
                  <thead>
                    <tr>
                      <th>Ticker</th>
                      <th>Flow Date</th>
                      <th>Contract</th>
                      <th>Prem</th>
                      <th>Tags</th>
                      <th>+1D</th>
                      <th>+3D</th>
                      <th>+5D</th>
                      <th>5D MFE</th>
                      <th>Verdict</th>
                    </tr>
                  </thead>
                  <tbody>
                    {outcomes.map((o, idx) => {
                      const fmtR = (v) => (v == null ? '—' : `${v >= 0 ? '+' : ''}${v.toFixed(1)}%`);
                      const colR = (v) => (v == null ? '#64748b' : v >= 0 ? '#34d399' : '#f87171');
                      const premS = o.est_premium >= 1e6 ? `$${(o.est_premium / 1e6).toFixed(2)}M` : `$${Math.round(o.est_premium / 1e3)}K`;
                      const vCol = o.verdict === 'BIG_WINNER' ? '#34d399' : o.verdict === 'FOLLOW_THROUGH' ? '#67e8f9' : o.verdict === 'FADED' ? '#f87171' : '#94a3b8';
                      return (
                        <tr key={`${o.ticker}-${o.flow_date}-${idx}`}>
                          <td>
                            <button
                              type="button"
                              className="opt-ledger-tkr-btn"
                              onClick={() => handleOpenDeepAnalytics(o.ticker)}
                            >
                              {o.ticker}
                            </button>
                          </td>
                          <td style={{ color: '#94a3b8' }}>{o.flow_date}</td>
                          <td style={{ color: '#e2e8f0', fontWeight: 700 }}>${o.strike}C {o.expiration?.slice(5)}</td>
                          <td style={{ color: '#fbbf24' }}>{premS}</td>
                          <td>
                            {o.is_repeat && <span className="opt-lu-mini-pill" style={{ color: '#6ee7b7', background: 'rgba(16,185,129,0.14)', borderColor: 'rgba(16,185,129,0.35)', marginRight: 3 }}>🔁</span>}
                            {o.is_sticky_open === true && <span className="opt-lu-mini-pill" style={{ color: '#c4b5fd', background: 'rgba(168,85,247,0.14)', borderColor: 'rgba(168,85,247,0.35)' }}>💎</span>}
                            {!o.is_repeat && o.is_sticky_open !== true && <span style={{ color: '#64748b' }}>—</span>}
                          </td>
                          <td style={{ color: colR(o.ret_1d), fontWeight: 700 }}>{fmtR(o.ret_1d)}</td>
                          <td style={{ color: colR(o.ret_3d), fontWeight: 700 }}>{fmtR(o.ret_3d)}</td>
                          <td style={{ color: colR(o.ret_5d), fontWeight: 700 }}>{fmtR(o.ret_5d)}</td>
                          <td style={{ color: '#67e8f9' }}>{o.mfe_5d != null ? `+${o.mfe_5d.toFixed(1)}%` : '—'}</td>
                          <td style={{ color: vCol, fontWeight: 800 }}>{String(o.verdict || '').replace(/_/g, ' ')}</td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        );
      })()}

      {/* THEME & SECTOR OPTIONS FLOW ROTATION STRIP */}
      {showSectorStrip && (Array.isArray(data?.theme_flow_summary) || Array.isArray(data?.sector_flow_summary)) && (() => {
        const isThemes = rotationGroupMode === 'themes';
        const isLiveRot = rotationHorizon === 'live';
        const rawItems = isThemes ? (data?.theme_flow_summary || []) : (data?.sector_flow_summary || []);
        const items = [...rawItems].sort((a, b) => (
          isLiveRot
            ? Math.abs(b.live_rotation_score ?? 0) - Math.abs(a.live_rotation_score ?? 0)
            : Math.abs(b.net_delta_flow ?? 0) - Math.abs(a.net_delta_flow ?? 0)
        ));
        if (!items.length) return null;
        return (
          <div style={{ marginBottom: '0.45rem' }}>
            <div className="opt-rotation-header">
              <div style={{ display: 'inline-flex', gap: '4px', alignItems: 'center' }}>
                <button
                  type="button"
                  className={`opt-view-btn ${isThemes ? 'active' : ''}`}
                  style={{ padding: '3px 10px', fontSize: '0.72rem' }}
                  onClick={() => setRotationGroupMode('themes')}
                >
                  🎯 Themes ({(data?.theme_flow_summary || []).length})
                </button>
                <button
                  type="button"
                  className={`opt-view-btn ${!isThemes ? 'active' : ''}`}
                  style={{ padding: '3px 10px', fontSize: '0.72rem' }}
                  onClick={() => setRotationGroupMode('sectors')}
                >
                  🏢 Sectors / ETFs ({(data?.sector_flow_summary || []).length})
                </button>
              </div>
              <span style={{ fontSize: '0.68rem', color: '#94a3b8' }}>
                Click any {isThemes ? 'Theme' : 'Sector'} card to filter · {isLiveRot ? 'Sorted by |Live Rotation Score|' : 'Sorted by $ Net Δ magnitude'}
              </span>
            </div>
            <div className="opt-sector-strip" data-testid="options-sector-strip">
              {items.map((grp) => {
                const keyName = isThemes ? grp.theme : grp.sector;
                const isAct = isThemes ? (selectedTheme === keyName) : (selectedSector === keyName);
                const label = keyName === 'Other' ? 'Broad / Other' : keyName;
                const isBull = isLiveRot ? (grp.live_rotation_score ?? grp.net_delta_flow) >= 0 : grp.net_delta_flow >= 0;
                const badgeLabel = isLiveRot ? (grp.live_label || grp.momentum_label) : grp.momentum_label;
                const badgeColor = isLiveRot ? (grp.live_color || grp.momentum_color || '#94a3b8') : (grp.momentum_color || '#94a3b8');
                return (
                  <button
                    key={keyName}
                    type="button"
                    className={`opt-sector-tile ${isAct ? 'active' : ''}`}
                    style={{ minWidth: isThemes ? '176px' : '158px' }}
                    onClick={() => {
                      if (isThemes) {
                        setSelectedTheme((prev) => (prev === keyName ? 'ALL' : keyName));
                      } else {
                        setSelectedSector((prev) => (prev === keyName ? 'ALL' : keyName));
                      }
                      setCurrentPage(1);
                    }}
                    title={`${keyName} (${grp.ticker_count}): Top ${(grp.top_tickers || []).join(', ')} · 1D: ${(grp.avg_ret_1d || 0) >= 0 ? '+' : ''}${grp.avg_ret_1d ?? 0}% · ΔCall vs 5D: ${(grp.avg_call_delta_5d || 0) >= 0 ? '+' : ''}${grp.avg_call_delta_5d ?? 0}% · 5D Ret: ${grp.avg_ret_5d >= 0 ? '+' : ''}${grp.avg_ret_5d}% · Sticky Whales: ${grp.whale_sticky_count}`}
                  >
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '4px' }}>
                      <span style={{ fontSize: '0.73rem', fontWeight: 700, color: '#f8fafc', whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis', maxWidth: '122px' }}>
                        {label}
                      </span>
                      <span style={{ fontSize: '0.63rem', color: '#94a3b8' }}>{grp.ticker_count}</span>
                    </div>
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', fontFamily: 'monospace', fontSize: '0.71rem', marginTop: '3px' }}>
                      <span style={{ fontWeight: 800, color: isBull ? '#34d399' : '#f87171' }}>
                        {formatSignedCompact(grp.net_delta_flow, true)}Δ
                      </span>
                      <span
                        style={{
                          fontSize: '0.6rem', fontWeight: 800, padding: '1px 4px', borderRadius: '4px',
                          background: `${badgeColor}22`,
                          color: badgeColor,
                        }}
                      >
                        {badgeLabel}
                      </span>
                    </div>
                    <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.62rem', color: '#94a3b8', marginTop: '2px' }}>
                      {isLiveRot ? (
                        <span>
                          1D {(grp.avg_ret_1d || 0) >= 0 ? '+' : ''}{Number(grp.avg_ret_1d || 0).toFixed(1)}% · ΔC {(grp.avg_call_delta_5d || 0) >= 0 ? '+' : ''}{Number(grp.avg_call_delta_5d || 0).toFixed(1)}%
                        </span>
                      ) : (
                        <span>{grp.avg_call_vol_pct}%C · 5D {grp.avg_ret_5d >= 0 ? '+' : ''}{grp.avg_ret_5d}%</span>
                      )}
                      <span style={{ color: '#fbbf24' }}>🐋 {grp.whale_sticky_count}</span>
                    </div>
                  </button>
                );
              })}
            </div>
          </div>
        );
      })()}

      {/* LENS 5: DEALER WALLS, T+1 STICKY WHALES & CROSS-ENGINE CONFLUENCE */}
      {scannerLens === 'walls_confluence' && (() => {
        const ucal = data?.unified_calibration || {};
        const setups = ucal.setups || {};
        const rthMeta = data?.rth_live_meta || {};
        const fbSum = ucal.feedback_summary || { total: 0, confirmed_winners: 0, false_positives: 0 };
        const setupCards = [
          { key: 'WHALE_STICKY_OPEN', label: '🐋 T+1 Sticky Call Whales' },
          { key: 'PUT_WALL_DEFENSE', label: '🧱 Put Wall + Pos GEX' },
          { key: 'GAMMA_UNCLENCH', label: '📅 OpEx Gamma Unclench' },
          { key: 'SUPER_CONFLUENCE', label: '🔗 Multi-Engine Confluence' },
        ];
        const subPresets = [
          { id: 'ALL', label: `All (${presetCounts.all || 0})`, sort: 'confluence_score' },
          { id: 'PUT_WALL_DEFENSE', label: `🧱 Put Wall Defense (${presetCounts.put_wall_defense || 0})`, sort: 'flow_impact_score', color: '#10b981' },
          { id: 'CALL_WALL_SQUEEZE', label: `🚀 Call Wall Squeeze (${presetCounts.call_wall_squeeze || 0})`, sort: 'flow_impact_score', color: '#f59e0b' },
          { id: 'GAMMA_UNCLENCH', label: `📅 OpEx Gamma Unclench (${presetCounts.gamma_unclench || 0})`, sort: 'flow_impact_score', color: '#a855f7' },
          { id: 'TERM_BACKWARDATION', label: `📐 Term Backwardation (${presetCounts.term_backwardation || 0})`, sort: 'iv_rank', color: '#38bdf8' },
          { id: 'WHALE_STICKY', label: `🐋 Sticky Whales T+1 (${presetCounts.whale_sticky || 0})`, sort: 'whale_stickiness_pct', color: '#fbbf24' },
          { id: 'SUPER_CONFLUENCE', label: `🔗 Super Confluence 2+ (${presetCounts.super_confluence || 0})`, sort: 'confluence_score', color: '#34d399' },
          { id: 'LIQUID_TICKET', label: `🎫 Executable Tickets A/B (${presetCounts.liquid_ticket || 0})`, sort: 'confluence_score', color: '#06b6d4' },
        ];
        return (
          <div className="opt-walls-deck" data-testid="walls-confluence-deck">
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.5rem' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: '0.6rem', flexWrap: 'wrap' }}>
                <strong style={{ color: '#f8fafc', fontSize: '0.88rem' }}>
                  🏛️ Dealer Walls, T+1 Sticky Whales &amp; Multi-Engine Confluence
                </strong>
                {rthMeta.live_rth_active && (
                  <span style={{ background: 'rgba(16,185,129,0.18)', color: '#34d399', border: '1px solid rgba(16,185,129,0.45)', padding: '2px 8px', borderRadius: '999px', fontSize: '0.68rem', fontWeight: 800 }}>
                    ● LIVE RTH ({rthMeta.tickers_refreshed || 150} Chains · {rthMeta.updated_at || 'Today'})
                  </span>
                )}
                <span style={{ fontSize: '0.7rem', color: '#94a3b8' }}>
                  Feedback: ✓ {fbSum.confirmed_winners || 0} / ✗ {fbSum.false_positives || 0}
                </span>
              </div>
              <div style={{ display: 'flex', gap: '0.45rem' }}>
                <button
                  type="button"
                  className="opt-fb-btn win"
                  style={{ padding: '4px 10px', fontSize: '0.73rem' }}
                  onClick={handleRthTopRefresh}
                  disabled={rthRefreshing}
                >
                  {rthRefreshing ? 'Refreshing Top-150...' : '⚡ Refresh Top-150 Live RTH'}
                </button>
                <button
                  type="button"
                  className="opt-fb-btn"
                  style={{ padding: '4px 10px', fontSize: '0.73rem', borderColor: 'rgba(56,189,248,0.45)', color: '#38bdf8' }}
                  onClick={handleRunUnifiedCalibrate}
                  disabled={unifiedCalibrating}
                >
                  {unifiedCalibrating ? 'Calibrating OOS...' : '🔄 Re-Calibrate OOS'}
                </button>
              </div>
            </div>

            <div className="opt-walls-oos-grid">
              {setupCards.map((sc) => {
                const oos = setups[sc.key]?.oos || {};
                const alp = Number(oos.alpha_5d || 0);
                return (
                  <div key={sc.key} className="opt-walls-oos-card">
                    <div style={{ fontWeight: 700, color: '#e2e8f0', marginBottom: '2px' }}>{sc.label}</div>
                    <div style={{ display: 'flex', justifyContent: 'space-between', fontFamily: 'monospace' }}>
                      <span style={{ color: alp >= 0 ? '#34d399' : '#f87171', fontWeight: 800 }}>
                        5D α vs SPY: {alp >= 0 ? '+' : ''}{alp}%
                      </span>
                      <span style={{ color: '#94a3b8' }}>
                        Beat SPY {oos.beat_spy_5d ?? 0}% · N={oos.n ?? 0}
                      </span>
                    </div>
                  </div>
                );
              })}
            </div>

            <div className="opt-flow-pills-deck" style={{ margin: 0, padding: 0, background: 'transparent', border: 'none' }}>
              {subPresets.map((p) => {
                const isAct = activePreset === p.id;
                return (
                  <button
                    key={p.id}
                    type="button"
                    className={`preset-pill compact ${isAct ? 'active' : ''}`}
                    style={p.color && !isAct ? { borderColor: `${p.color}77`, color: p.color } : undefined}
                    onClick={() => { setActivePreset(p.id); setSortBy(p.sort); setCurrentPage(1); }}
                  >
                    {p.label}
                  </button>
                );
              })}
            </div>
          </div>
        );
      })()}

      {/* LENS 2: WALK-FORWARD EVENT VOLATILITY, KINK & CLEAN VRP OOS CALIBRATION STRIP */}
      {scannerLens === 'event_vol' && data?.event_vol_summary && (() => {
        const evs = data.event_vol_summary;
        const regs = evs.oos_proof?.regimes || {};
        const kinkOos = regs.EVENT_KINK?.oos || { avg_fwd_iv_chg_5d: -37.6, crush_rate_8pt_pct: 75.1, iv_overpriced_pct: 91.0 };
        const richOos = regs.CLEAN_RICH_SELL?.oos || { iv_overpriced_pct: 84.6, in_raw_1s_pct: 81.2 };
        const cheapOos = regs.CLEAN_CHEAP_BUY?.oos || { iv_overpriced_pct: 36.5, avg_fwd_iv_chg_5d: 7.4 };
        const crushOos = regs.POST_CRUSH_BUY?.oos || { avg_fwd_iv_chg_5d: 16.2, iv_overpriced_pct: 37.1 };
        const totalOos = evs.oos_proof?.oos_samples || 41339;
        const underpricedPct = (100 - (cheapOos.iv_overpriced_pct ?? 36.5)).toFixed(1);
        return (
          <div className="event-vol-oos-strip">
            <div className="ev-oos-head">
              <span className="ev-oos-title">⚡ Event Vol / Term-Kink &amp; Clean VRP Engine</span>
              <span className="ev-oos-sub">
                Walk-Forward Zero-Lookahead OOS Proof (n={totalOos.toLocaleString()} ticker-days · Click card to scan)
              </span>
            </div>
            <div className="ev-oos-cards">
              <button
                type="button"
                className={`ev-oos-card kink ${activePreset === 'EVENT_KINK' ? 'active' : ''}`}
                onClick={() => { setActivePreset('EVENT_KINK'); setSortBy('event_kink_pts'); setCurrentPage(1); }}
              >
                <div className="ev-oos-top">
                  <span>⚡ Event Kink Traps</span>
                  <strong>{evs.event_kink_count || 0}</strong>
                </div>
                <div className="ev-oos-meta">
                  OOS Avg 5D IV: <span style={{ color: '#fda4af' }}>{kinkOos.avg_fwd_iv_chg_5d}%</span> · Crush Rate: {kinkOos.crush_rate_8pt_pct}%
                </div>
              </button>
              <button
                type="button"
                className={`ev-oos-card rich ${activePreset === 'CLEAN_RICH_VRP' ? 'active' : ''}`}
                onClick={() => { setActivePreset('CLEAN_RICH_VRP'); setSortBy('clean_vrp_desc'); setCurrentPage(1); }}
              >
                <div className="ev-oos-top">
                  <span>💰 Clean Rich VRP (Sell)</span>
                  <strong>{evs.clean_rich_count || 0}</strong>
                </div>
                <div className="ev-oos-meta">
                  OOS IV&gt;RV5: <span style={{ color: '#fcd34d' }}>{richOos.iv_overpriced_pct}%</span> · ±1σ Hold: {richOos.in_raw_1s_pct}%
                </div>
              </button>
              <button
                type="button"
                className={`ev-oos-card cheap ${activePreset === 'CLEAN_CHEAP_VRP' ? 'active' : ''}`}
                onClick={() => { setActivePreset('CLEAN_CHEAP_VRP'); setSortBy('clean_vrp_asc'); setCurrentPage(1); }}
              >
                <div className="ev-oos-top">
                  <span>🎯 Clean Cheap VRP (Buy)</span>
                  <strong>{evs.clean_cheap_count || 0}</strong>
                </div>
                <div className="ev-oos-meta">
                  OOS Underpriced: <span style={{ color: '#6ee7b7' }}>{underpricedPct}%</span> · 5D IV Δ: +{cheapOos.avg_fwd_iv_chg_5d}%
                </div>
              </button>
              <button
                type="button"
                className={`ev-oos-card crush ${activePreset === 'POST_CRUSH_RESET' ? 'active' : ''}`}
                onClick={() => { setActivePreset('POST_CRUSH_RESET'); setSortBy('iv_chg_5d_asc'); setCurrentPage(1); }}
              >
                <div className="ev-oos-top">
                  <span>🔄 Post-Crush Reset</span>
                  <strong>{evs.post_crush_count || 0}</strong>
                </div>
                <div className="ev-oos-meta">
                  OOS 5D IV Rebound: <span style={{ color: '#7dd3fc' }}>+{crushOos.avg_fwd_iv_chg_5d}%</span> · IV&gt;RV5: {crushOos.iv_overpriced_pct}%
                </div>
              </button>
            </div>
          </div>
        );
      })()}

      {/* LENS 1: WALK-FORWARD VANNA-FUELED RALLY SCANNER (FEEDBACK + BACKTEST LOOP) */}
      {scannerLens === 'vanna' && data?.vanna_rally_summary && (() => {
        const vrs = data.vanna_rally_summary;
        const proof = vrs.oos_proof || {};
        const hl = proof.headline || {};
        const ignOos = proof.buckets?.VANNA_IGNITION?.oos || {};
        const cruOos = proof.buckets?.VANNA_CRUISING?.oos || {};
        const exhOos = proof.buckets?.VANNA_EXHAUSTED?.oos || {};
        const iters = Array.isArray(proof.iterations) ? proof.iterations : [];
        const gates = proof.gates || {};
        const totalOos = proof.oos_samples || 18838;
        const fbCount = Math.max(vrs.feedback_count || 0, vannaFeedbackList.length);

        return (
          <div className="vanna-oos-strip" data-testid="vanna-rally-oos-strip">
            <div className="ev-oos-head">
              <div style={{ display: 'flex', alignItems: 'center', gap: '8px', flexWrap: 'wrap' }}>
                <span className="ev-oos-title">🔥 Vanna-Fueled Rally Scanner (Feedback + Backtest)</span>
                <span className="vanna-gate-chip" data-testid="vanna-gates-badge">
                  {proof.all_gates_passed ? '✓ OOS GATES PASSED (4/4)' : '⚠ CALIBRATING'}
                </span>
              </div>
              <div style={{ display: 'flex', alignItems: 'center', gap: '8px', flexWrap: 'wrap' }}>
                <span className="ev-oos-sub">
                  OOS Holdout (n={Number(totalOos).toLocaleString()} · Edge {hl.oos_edge_vs_exhausted_pct >= 0 ? '+' : ''}{hl.oos_edge_vs_exhausted_pct ?? 1.81}%)
                </span>
                <button
                  type="button"
                  className="vanna-ctrl-btn"
                  data-testid="vanna-loop-toggle-btn"
                  onClick={() => setShowVannaLoopDrawer((v) => !v)}
                >
                  📊 Backtest Loop ({iters.length || 4} Iters)
                </button>
                <button
                  type="button"
                  className="vanna-ctrl-btn"
                  onClick={handleRunVannaCalibration}
                  disabled={vannaCalibrating}
                  title="Re-run Feedback -> Diagnosis -> Walk-Forward OOS Backtest loop"
                >
                  {vannaCalibrating ? '⏳ Re-Calibrating...' : '🔄 Re-Calibrate'}
                </button>
                <span className="vanna-fb-count">Feedback: {fbCount}</span>
              </div>
            </div>

            <div className="vanna-oos-cards">
              <button
                type="button"
                data-testid="vanna-card-ignition"
                className={`ev-oos-card vanna-ign ${activePreset === 'VANNA_RALLY' ? 'active' : ''}`}
                onClick={() => {
                  if (activePreset === 'VANNA_RALLY') {
                    setActivePreset('ALL');
                    setSortBy('priority');
                  } else {
                    setActivePreset('VANNA_RALLY');
                    setSortBy('vanna_rally_score');
                  }
                  setCurrentPage(1);
                }}
              >
                <div className="ev-oos-top">
                  <span>🔥 Vanna Ignition (Prime Rally)</span>
                  <strong>{vrs.ignition_count || 0}</strong>
                </div>
                <div className="ev-oos-meta">
                  OOS 5D Alpha: <span style={{ color: '#6ee7b7' }}>+{ignOos.avg_alpha_vs_spy_pct ?? hl.oos_ignition_alpha_5d_pct ?? 1.53}%</span> · Beat SPY: {ignOos.beat_spy_pct ?? hl.oos_ignition_beat_spy_pct ?? 55.2}% · MDD: {ignOos.avg_mdd_5d_pct ?? hl.oos_ignition_mdd_5d_pct ?? -4.09}%
                </div>
              </button>

              <button
                type="button"
                data-testid="vanna-card-cruising"
                className={`ev-oos-card vanna-cru ${activePreset === 'VANNA_CRUISING' ? 'active' : ''}`}
                onClick={() => {
                  if (activePreset === 'VANNA_CRUISING') {
                    setActivePreset('ALL');
                    setSortBy('priority');
                  } else {
                    setActivePreset('VANNA_CRUISING');
                    setSortBy('vanna_rally_score');
                  }
                  setCurrentPage(1);
                }}
              >
                <div className="ev-oos-top">
                  <span>⚡ Vanna Cruising (Tailwind)</span>
                  <strong>{vrs.cruising_count || 0}</strong>
                </div>
                <div className="ev-oos-meta">
                  OOS 5D Alpha: <span style={{ color: '#7dd3fc' }}>{(cruOos.avg_alpha_vs_spy_pct ?? hl.oos_cruising_alpha_5d_pct ?? 0.28) >= 0 ? '+' : ''}{cruOos.avg_alpha_vs_spy_pct ?? hl.oos_cruising_alpha_5d_pct ?? 0.28}%</span> · Beat SPY: {cruOos.beat_spy_pct ?? 50.0}% · MDD: {cruOos.avg_mdd_5d_pct ?? -5.2}%
                </div>
              </button>

              <button
                type="button"
                data-testid="vanna-card-exhausted"
                className={`ev-oos-card vanna-exh ${activePreset === 'VANNA_EXHAUSTED' ? 'active' : ''}`}
                onClick={() => {
                  if (activePreset === 'VANNA_EXHAUSTED') {
                    setActivePreset('ALL');
                    setSortBy('priority');
                  } else {
                    setActivePreset('VANNA_EXHAUSTED');
                    setSortBy('vanna_fuel_asc');
                  }
                  setCurrentPage(1);
                }}
              >
                <div className="ev-oos-top">
                  <span>⛽ Vanna Exhausted (Book Profits)</span>
                  <strong>{vrs.exhausted_count || 0}</strong>
                </div>
                <div className="ev-oos-meta">
                  OOS 5D Alpha: <span style={{ color: '#fda4af' }}>{exhOos.avg_alpha_vs_spy_pct ?? hl.oos_exhausted_alpha_5d_pct ?? -0.28}%</span> · MDD: {exhOos.avg_mdd_5d_pct ?? hl.oos_exhausted_mdd_5d_pct ?? -7.24}% · DeepDD: {exhOos.deep_dd_5pct_rate ?? 49.0}%
                </div>
              </button>
            </div>

            {showVannaLoopDrawer && (
              <div className="vanna-loop-drawer" data-testid="vanna-loop-drawer">
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '6px' }}>
                  <strong style={{ color: '#38bdf8', fontSize: '0.76rem' }}>
                    ITERATIVE FEEDBACK → DIAGNOSIS → CORRECTION → LOCKED OOS LOG ({proof.date_range?.start} → {proof.date_range?.end}, Split {proof.split_date})
                  </strong>
                  <span style={{ fontSize: '0.68rem', color: '#94a3b8', fontFamily: 'monospace' }}>
                    Params: Fuel ≥ {vrs.deployed_params?.fuel_ignition_min}% · IV ≤ {vrs.deployed_params?.max_iv_pct}% · Net GEX ≥ 0 · Ret5D ≥ {vrs.deployed_params?.min_ret_5d}%
                  </span>
                </div>
                <div className="vanna-iter-table-wrap">
                  <table className="vanna-iter-table">
                    <thead>
                      <tr>
                        <th>Iter</th>
                        <th>Stage</th>
                        <th>Sample (N)</th>
                        <th>5D Alpha vs SPY</th>
                        <th>Beat SPY %</th>
                        <th>5D Avg MDD</th>
                        <th>Edge vs Exhausted</th>
                        <th>Diagnosis &amp; Correction</th>
                      </tr>
                    </thead>
                    <tbody>
                      {iters.map((it) => (
                        <tr key={it.iteration}>
                          <td><strong>#{it.iteration}</strong></td>
                          <td>{it.name}</td>
                          <td>{it.oos_n != null ? `OOS ${it.oos_n} (Tr ${it.train_n})` : `Tr ${it.train_n}`}</td>
                          <td style={{ color: (it.oos_alpha_5d_pct ?? it.train_alpha_5d_pct) >= 0 ? '#10b981' : '#f43f5e', fontWeight: 700 }}>
                            {((it.oos_alpha_5d_pct ?? it.train_alpha_5d_pct) >= 0 ? '+' : '')}{it.oos_alpha_5d_pct ?? it.train_alpha_5d_pct}%
                          </td>
                          <td>{it.oos_beat_spy_pct ?? it.train_beat_spy_pct}%</td>
                          <td>{it.oos_mdd_5d_pct ?? it.train_mdd_5d_pct}%</td>
                          <td style={{ color: '#38bdf8', fontWeight: 700 }}>
                            {((it.oos_edge_vs_exhausted_pct ?? it.train_edge_vs_exhausted_pct) >= 0 ? '+' : '')}{it.oos_edge_vs_exhausted_pct ?? it.train_edge_vs_exhausted_pct}%
                          </td>
                          <td style={{ color: '#cbd5e1', maxWidth: '340px' }}>{it.diagnosis}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                <div style={{ display: 'flex', justifyContent: 'space-between', flexWrap: 'wrap', gap: '6px', fontSize: '0.67rem', fontFamily: 'monospace', color: '#94a3b8' }}>
                  <span>
                    Gates: G1 Edge ≥ +1.5% ({gates.G1_oos_ignition_positive_alpha_and_edge ? '✓' : '✗'}) · G2 Beats Baseline ({gates.G2_oos_ignition_beats_all_rallies_alpha_and_mdd ? '✓' : '✗'}) · G3 Exhausted Warning ({gates.G3_exhausted_negative_alpha_warning ? '✓' : '✗'}) · G4 Unit Parity ({gates.G4_unit_synthetic_separation ? '✓' : '✗'})
                  </span>
                  <span>
                    {proof.feedback_summary?.diagnosis_note}
                  </span>
                </div>
              </div>
            )}
          </div>
        );
      })()}

      {/* LENS 3: FLOW & TECHNICAL PRESET PILLS (Only visible under Flow lens) */}
      {scannerLens === 'flow' && (
        <div className="opt-flow-pills-deck">
          {[
            { id: 'ALL', label: `All (${presetCounts.all || 0})`, sort: 'priority' },
            { id: 'HIGHEST_FLOW_IMPACT', label: `⚡ High Flow (${presetCounts.flow_impact || 0})`, sort: 'flow_impact_score', color: '#f59e0b' },
            { id: 'CLEAN_BULLISH_SETUPS', label: `🎯 Clean Bull (${presetCounts.clean_bullish || 0})`, sort: 'flow_impact_score', color: '#10b981' },
            { id: 'OPTIONS_TAILWIND', label: `🚀 Tailwind (${presetCounts.tailwind || 0})`, sort: 'flow_impact_score', color: '#00E676' },
            { id: 'WHALE_SWEEPS', label: `🐋 Whales (${presetCounts.whale || 0})`, sort: 'vol_ratio' },
            { id: 'CALL_ACCUMULATION', label: `📈 Call Acc (${presetCounts.call_acc || 0})`, sort: 'priority' },
            { id: 'VOL_SQUEEZE', label: `💥 Vol Sqz (${presetCounts.vol_squeeze || 0})`, sort: 'iv_rank' },
            { id: 'VOL_CRUSH', label: `📉 Vol Crush (${presetCounts.vol_crush || 0})`, sort: 'iv_rank' },
            { id: 'PUT_HEDGING', label: `🛡️ Put Hedge (${presetCounts.put_hedge || 0})`, sort: 'skew_rank' },
            { id: 'BULLISH_BIAS', label: `Call Dom (${presetCounts.call_dom || 0})`, sort: 'priority' },
          ].map((p) => {
            const isAct = activePreset === p.id;
            return (
              <button
                key={p.id}
                type="button"
                className={`preset-pill compact ${isAct ? 'active' : ''}`}
                style={p.color && !isAct ? { borderColor: `${p.color}77`, color: p.color } : undefined}
                onClick={() => { setActivePreset(p.id); setSortBy(p.sort); setCurrentPage(1); }}
              >
                {p.label}
              </button>
            );
          })}
        </div>
      )}

      {/* UNIFIED SINGLE-ROW WORKSPACE TOOLBAR (Active Filter + Activity + Search + Sort) */}
      <div className="opt-toolbar">
        <div className="opt-toolbar-left">
          <span className="opt-showing-pill">
            Showing <strong>{filteredRecords.length.toLocaleString()}</strong> / {presetCounts.all || 0}
          </span>
          {selectedSector !== 'ALL' && (
            <button
              type="button"
              className="opt-clear-filter-btn"
              onClick={() => { setSelectedSector('ALL'); setCurrentPage(1); }}
            >
              Sector: <strong>{selectedSector}</strong> ✕
            </button>
          )}
          {selectedTheme !== 'ALL' && (
            <button
              type="button"
              className="opt-clear-filter-btn"
              onClick={() => { setSelectedTheme('ALL'); setCurrentPage(1); }}
            >
              Theme: <strong>{selectedTheme}</strong> ✕
            </button>
          )}
          {activePreset !== 'ALL' && (
            <button
              type="button"
              className="opt-clear-filter-btn"
              onClick={() => { setActivePreset('ALL'); setSortBy('priority'); setCurrentPage(1); }}
            >
              Filter: <strong>{activePreset}</strong> ✕
            </button>
          )}
        </div>

        <div className="opt-toolbar-right">
          <select
            value={minVolTier}
            onChange={(e) => setMinVolTier(e.target.value)}
            className="sort-select compact"
            title="Filter by contract trading activity"
          >
            <option value="ALL">OI &amp; Vol ≥ 1K</option>
            <option value="ACTIVE">Vol ≥ 2,500</option>
            <option value="LIQUID">Vol ≥ 10,000</option>
          </select>

          <div className="search-bar-composite">
            <div className="search-input-wrap">
              <Search size={13} className="search-icon" />
              <input
                type="text"
                placeholder="Ticker (e.g. NVDA)..."
                value={searchQuery}
                onChange={(e) => {
                  const val = e.target.value;
                  setSearchQuery(val);
                  if (val.trim()) prefetchDeepAnalytics(val.trim().toUpperCase());
                }}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' && searchQuery.trim()) handleCheckStock(searchQuery);
                }}
                className="screener-search-input compact"
              />
              {searchQuery && (
                <button className="search-clear-btn" onClick={() => setSearchQuery('')} title="Clear" type="button">✕</button>
              )}
            </div>
            <button
              className="check-stock-btn compact"
              onClick={() => handleCheckStock(searchQuery)}
              disabled={!searchQuery.trim()}
              title="Open deep options analytics for ticker"
              type="button"
            >
              <Zap size={12} /> Inspect
            </button>
          </div>

          <select
            value={sortBy}
            onChange={(e) => setSortBy(e.target.value)}
            className="sort-select compact"
          >
            <option value="flow_impact_score">Sort: ⚡ Flow Impact</option>
            <option value="vanna_rally_score">Sort: 🔥 Vanna Rally Score</option>
            <option value="vanna_fuel_asc">Sort: ⛽ Vanna Empty</option>
            <option value="notional_flow">Sort: 💰 Notional $</option>
            <option value="net_delta_flow">Sort: 🎯 Net Delta $</option>
            <option value="priority">Sort: Conviction</option>
            <option value="vol_ratio">Sort: Vol Ratio (x)</option>
            <option value="oi_chg_5d_pct">Sort: 5D OI Δ%</option>
            <option value="event_kink_pts">Sort: ⚡ Kink pts</option>
            <option value="clean_vrp_desc">Sort: 💰 Rich cVRP</option>
            <option value="clean_vrp_asc">Sort: 🎯 Cheap cVRP</option>
            <option value="iv_chg_5d_asc">Sort: 🔄 5D IV Drop</option>
            <option value="iv_rank">Sort: 52W IV Rank</option>
            <option value="skew_rank">Sort: 30D Skew Rank</option>
            <option value="total_vol">Sort: Total Vol</option>
            <option value="bf_stage_rank">Sort: 🚀 BF Stage 2</option>
            <option value="bf_ret_since_sig">Sort: 📈 BF Return %</option>
          </select>
        </div>
      </div>

      {/* COLLAPSIBLE 1-LINE ACTIVE FILTER & RULE BAR */}
      {(() => {
        const activeGuide = OPTIONS_SCREENER_GUIDE.presets.find(p => p.id === activePreset);
        if (!activeGuide) return null;
        return (
          <div className="opt-rule-strip" style={{ borderColor: `${activeGuide.color}55` }}>
            <div className="opt-rule-top">
              <div style={{ display: 'flex', alignItems: 'center', gap: '8px', flexWrap: 'wrap', minWidth: 0 }}>
                <span className="opt-rule-badge" style={{ background: `${activeGuide.color}22`, color: activeGuide.color, borderColor: `${activeGuide.color}66` }}>
                  {activeGuide.badge}
                </span>
                <span className="opt-rule-priority">{activeGuide.priority}</span>
                <code className="opt-rule-code" title={activeGuide.formula}>{activeGuide.formula}</code>
              </div>
              <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
                <button
                  type="button"
                  className="vanna-ctrl-btn"
                  onClick={() => setShowRuleBanner((v) => !v)}
                >
                  {showRuleBanner ? 'Hide Playbook ▴' : 'ℹ️ Formula & Playbook ▾'}
                </button>
              </div>
            </div>
            {showRuleBanner && (
              <div className="opt-rule-details">
                <div><strong style={{ color: '#cbd5e1' }}>What It Captures: </strong><span>{activeGuide.meaning}</span></div>
                <div><strong style={{ color: '#38bdf8' }}>Dealer Positioning: </strong><span>{activeGuide.dealerMechanics}</span></div>
                <div><strong style={{ color: '#10b981' }}>Trade Playbook: </strong><span>{activeGuide.playbook}</span></div>
              </div>
            )}
          </div>
        );
      })()}

      {/* 🎣 SECTOR BOTTOM-FISHER 1-3 WEEK POST-SIGNAL PROGRESSION & STAGE 2 GRADUATION DASHBOARD */}
      {activePreset === 'BOTTOM_FISHER' && data?.bottom_fisher_cohort && (() => {
        const bfc = data.bottom_fisher_cohort;
        const outcomeCards = [
          {
            key: 'ALL',
            label: 'All 1–3W Signals',
            count: bfc.total_1_3w_signals || 0,
            pct: '100%',
            color: '#38bdf8',
            sub: `${bfc.positive_win_rate_pct || 0}% Win Rate · Avg Peak +${bfc.avg_max_gain_pct || 0}%`
          },
          {
            key: 'STAGE2_GRADUATED',
            label: '🚀 Graduated to Stage 2',
            count: bfc.stage2_graduated_count || 0,
            pct: `${bfc.stage2_graduated_pct || 0}%`,
            color: '#10b981',
            sub: 'Cleared Both 50-SMA & 200-SMA'
          },
          {
            key: 'STAGE2A_BREAKOUT',
            label: '🟢 Stage 2A (>50-SMA)',
            count: bfc.stage2a_breakout_count || 0,
            pct: `${bfc.stage2a_breakout_pct || 0}%`,
            color: '#34d399',
            sub: 'Reclaimed 50-SMA & 20-SMA'
          },
          {
            key: 'STAGE1B_ADVANCING',
            label: '📈 Stage 1B Advancing',
            count: bfc.stage1b_advancing_count || 0,
            pct: `${bfc.stage1b_advancing_pct || 0}%`,
            color: '#06b6d4',
            sub: 'Holding >20-SMA · Marching to 50-SMA'
          },
          {
            key: 'BASE_DIGESTION',
            label: '⏳ Stage 1 Base Retest',
            count: bfc.base_digestion_count || 0,
            pct: `${bfc.base_digestion_pct || 0}%`,
            color: '#f59e0b',
            sub: 'Defending Pre-Signal Pivot Low'
          },
          {
            key: 'FAILED_BREAKDOWN',
            label: '❌ Failed (Stage 4)',
            count: bfc.failed_breakdown_count || 0,
            pct: `${bfc.failed_breakdown_pct || 0}%`,
            color: '#ef4444',
            sub: 'Lost 20-SMA / Undercut Support'
          }
        ];

        return (
          <div
            style={{
              margin: '0 0 1.1rem 0',
              padding: '1rem 1.2rem',
              borderRadius: '12px',
              background: 'linear-gradient(145deg, rgba(15, 23, 42, 0.95), rgba(2, 6, 23, 0.92))',
              border: '1px solid rgba(56, 189, 248, 0.35)',
              boxShadow: '0 8px 28px rgba(2, 6, 23, 0.6)',
              display: 'flex',
              flexDirection: 'column',
              gap: '0.85rem'
            }}
          >
            {/* Top Bar: View Switcher & Cohort Summary */}
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.75rem' }}>
              <div>
                <div style={{ display: 'flex', alignItems: 'center', gap: '0.6rem', flexWrap: 'wrap' }}>
                  <span style={{ fontSize: '0.95rem', fontWeight: 800, color: '#f8fafc', letterSpacing: '0.01em' }}>
                    🎣 Sector Bottom-Fisher: 1–3 Week Post-Signal Progression & Stage 2 Graduation Tracker
                  </span>
                  <span
                    style={{
                      padding: '0.18rem 0.55rem',
                      borderRadius: '999px',
                      background: 'rgba(16, 185, 129, 0.16)',
                      border: '1px solid rgba(16, 185, 129, 0.45)',
                      color: '#34d399',
                      fontSize: '0.72rem',
                      fontWeight: 700,
                      fontFamily: 'monospace'
                    }}
                  >
                    {bfc.total_stage2_advance_count} Stocks ({bfc.total_stage2_advance_pct}%) Cleared 50-SMA / Advanced to Stage 2
                  </span>
                </div>
                <div style={{ fontSize: '0.75rem', color: '#94a3b8', marginTop: '3px' }}>
                  Tracks every stock discovered by <strong>Sector Bottom-Fisher 1 to 3 weeks ago (5–21 trading days)</strong> across Week 1 (+5D), Week 2 (+10D), and Week 3 (+15D) to verify whether it <strong>graduated into Stage 2</strong> or <strong>failed back into Stage 4</strong>.
                </div>
              </div>

              {/* View Mode Switcher: 1-3W Historical Cohort vs Today's New Signals */}
              <div style={{ display: 'flex', gap: '0.45rem', background: 'rgba(2, 6, 23, 0.8)', padding: '4px', borderRadius: '8px', border: '1px solid rgba(148, 163, 184, 0.2)' }}>
                <button
                  type="button"
                  onClick={() => {
                    setBfViewMode('COHORT_1_3W');
                    setSortBy('bf_stage_rank');
                  }}
                  style={{
                    padding: '0.42rem 0.85rem',
                    borderRadius: '6px',
                    border: 'none',
                    background: bfViewMode === 'COHORT_1_3W' ? '#38bdf8' : 'transparent',
                    color: bfViewMode === 'COHORT_1_3W' ? '#020617' : '#94a3b8',
                    fontWeight: 700,
                    fontSize: '0.76rem',
                    cursor: 'pointer'
                  }}
                >
                  📊 1–3W Post-Signal Cohort ({bfc.total_1_3w_signals || 0})
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setBfViewMode('ACTIVE_TODAY');
                    setBfVintageFilter('ALL');
                    setBfOutcomeFilter('ALL');
                    setSortBy('flow_impact_score');
                  }}
                  style={{
                    padding: '0.42rem 0.85rem',
                    borderRadius: '6px',
                    border: 'none',
                    background: bfViewMode === 'ACTIVE_TODAY' ? '#10b981' : 'transparent',
                    color: bfViewMode === 'ACTIVE_TODAY' ? '#020617' : '#94a3b8',
                    fontWeight: 700,
                    fontSize: '0.76rem',
                    cursor: 'pointer'
                  }}
                >
                  🎣 Today&apos;s Active Signals ({bfc.active_today_count || 0})
                </button>
              </div>
            </div>

            {/* 6 Clickable Outcome Filter Cards */}
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(175px, 1fr))', gap: '0.6rem' }}>
              {outcomeCards.map(card => {
                const isSelected = bfViewMode === 'COHORT_1_3W' && bfOutcomeFilter === card.key;
                return (
                  <div
                    key={card.key}
                    onClick={() => {
                      setBfViewMode('COHORT_1_3W');
                      setBfOutcomeFilter(card.key);
                      if (card.key === 'FAILED_BREAKDOWN') {
                        setSortBy('bf_ret_since_sig');
                      } else if (card.key !== 'ALL') {
                        setSortBy('bf_ret_since_sig');
                      } else {
                        setSortBy('bf_stage_rank');
                      }
                    }}
                    style={{
                      padding: '0.65rem 0.8rem',
                      borderRadius: '9px',
                      background: isSelected ? `${card.color}20` : 'rgba(15, 23, 42, 0.75)',
                      border: isSelected ? `1.5px solid ${card.color}` : '1px solid rgba(148, 163, 184, 0.16)',
                      cursor: 'pointer',
                      transition: 'all 0.15s ease'
                    }}
                    title={`Click to filter 1–3W Sector Bottom-Fisher cohort by: ${card.label}`}
                  >
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '4px' }}>
                      <span style={{ fontSize: '0.73rem', fontWeight: 700, color: card.color }}>{card.label}</span>
                      <span
                        style={{
                          fontSize: '0.68rem',
                          fontFamily: 'monospace',
                          padding: '1px 5px',
                          borderRadius: '4px',
                          background: `${card.color}22`,
                          color: card.color,
                          fontWeight: 700
                        }}
                      >
                        {card.pct}
                      </span>
                    </div>
                    <div style={{ fontSize: '1.15rem', fontWeight: 800, color: '#f8fafc', fontFamily: 'monospace' }}>
                      {card.count.toLocaleString()} <span style={{ fontSize: '0.72rem', fontWeight: 500, color: '#94a3b8' }}>stocks</span>
                    </div>
                    <div style={{ fontSize: '0.68rem', color: '#94a3b8', marginTop: '2px' }}>{card.sub}</div>
                  </div>
                );
              })}
            </div>

            {/* Bottom Vintage Filter Bar */}
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.5rem', paddingTop: '0.2rem', borderTop: '1px solid rgba(148, 163, 184, 0.12)' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: '0.45rem', flexWrap: 'wrap' }}>
                <span style={{ fontSize: '0.73rem', color: '#94a3b8', fontWeight: 600 }}>Signal Vintage Horizon:</span>
                {[
                  { id: 'ALL', label: `All 1–3W Signals (${bfc.total_1_3w_signals || 0})` },
                  { id: '1W_AGO', label: `1W Ago · 5–9d (${bfc.vintages?.['1W_AGO'] || 0})` },
                  { id: '2W_AGO', label: `2W Ago · 10–14d (${bfc.vintages?.['2W_AGO'] || 0})` },
                  { id: '3W_AGO', label: `3W Ago · 15–21d (${bfc.vintages?.['3W_AGO'] || 0})` },
                  { id: 'NEW_THIS_WEEK', label: `New This Week · 1–4d (${bfc.vintages?.['NEW_THIS_WEEK'] || 0})` }
                ].map(v => (
                  <button
                    key={v.id}
                    type="button"
                    onClick={() => {
                      setBfViewMode('COHORT_1_3W');
                      setBfVintageFilter(v.id);
                    }}
                    style={{
                      padding: '0.25rem 0.65rem',
                      borderRadius: '6px',
                      border: bfVintageFilter === v.id && bfViewMode === 'COHORT_1_3W' ? '1px solid #38bdf8' : '1px solid rgba(148, 163, 184, 0.22)',
                      background: bfVintageFilter === v.id && bfViewMode === 'COHORT_1_3W' ? 'rgba(56, 189, 248, 0.18)' : 'rgba(2, 6, 23, 0.5)',
                      color: bfVintageFilter === v.id && bfViewMode === 'COHORT_1_3W' ? '#38bdf8' : '#cbd5e1',
                      fontSize: '0.72rem',
                      fontWeight: 600,
                      cursor: 'pointer'
                    }}
                  >
                    {v.label}
                  </button>
                ))}
              </div>
              <div style={{ display: 'flex', gap: '0.9rem', fontSize: '0.73rem', fontFamily: 'monospace', color: '#cbd5e1' }}>
                <span>
                  Avg Peak Excursion (MFE): <strong style={{ color: '#10b981' }}>+{bfc.avg_max_gain_pct}%</strong>
                </span>
                <span>
                  Positive Follow-Through: <strong style={{ color: '#38bdf8' }}>{bfc.positive_win_rate_pct}%</strong>
                </span>
              </div>
            </div>

            {/* Underlying Options Flow Signal Filter Bar (Multi-Signal Visibility inside Sector Bottom-Fisher) */}
            {(() => {
              const bfPool = (data?.records || []).filter(r => {
                if (bfViewMode === 'COHORT_1_3W') {
                  if (!r.bf_progression) return false;
                  if (bfVintageFilter === 'NEW_THIS_WEEK') return r.bf_progression.week_bucket === 'NEW_THIS_WEEK';
                  if (!r.bf_progression.has_1_3w_signal) return false;
                  if (bfVintageFilter !== 'ALL' && r.bf_progression.week_bucket !== bfVintageFilter) return false;
                  if (bfOutcomeFilter !== 'ALL' && r.bf_progression.outcome_key !== bfOutcomeFilter) return false;
                  return true;
                }
                return hasSignal(r, 'BOTTOM_FISHER') || (r.is_bottom_fisher && !r.is_stage2);
              });
              const flowChips = [
                { id: 'ALL', label: 'All Flow Signals', count: bfPool.length, color: '#38bdf8' },
                { id: 'OPTIONS_TAILWIND', label: '🚀 Options Tailwind', count: bfPool.filter(r => hasSignal(r, 'OPTIONS_TAILWIND')).length, color: '#10b981' },
                { id: 'CALL_OI_UNWIND', label: '⚠️ Call OI Unwinding', count: bfPool.filter(r => hasSignal(r, 'CALL_OI_UNWIND') || r.bf_progression?.is_oi_unwinding).length, color: '#f59e0b' },
                { id: 'VOL_SQUEEZE', label: '💥 Vol Squeeze', count: bfPool.filter(r => hasSignal(r, 'VOL_SQUEEZE')).length, color: '#c084fc' },
                { id: 'WHALE_SWEEPS', label: '🐋 Whale Sweeps', count: bfPool.filter(r => hasSignal(r, 'WHALE_SWEEPS')).length, color: '#f59e0b' },
                { id: 'CALL_ACCUMULATION', label: '🚀 Call Accumulation', count: bfPool.filter(r => hasSignal(r, 'CALL_ACCUMULATION')).length, color: '#10b981' },
                { id: 'VOL_CRUSH', label: '📉 Vol Crush / Decay', count: bfPool.filter(r => hasSignal(r, 'VOL_CRUSH')).length, color: '#06b6d4' },
                { id: 'BULLISH_BIAS', label: '📈 Call Dominance', count: bfPool.filter(r => hasSignal(r, 'BULLISH_BIAS')).length, color: '#34d399' },
                { id: 'PUT_HEDGING', label: '🛡️ Put Hedge', count: bfPool.filter(r => hasSignal(r, 'PUT_HEDGING')).length, color: '#ef4444' }
              ];
              return (
                <div style={{ display: 'flex', alignItems: 'center', gap: '0.45rem', flexWrap: 'wrap', paddingTop: '0.35rem', borderTop: '1px solid rgba(148, 163, 184, 0.12)' }}>
                  <span style={{ fontSize: '0.73rem', color: '#94a3b8', fontWeight: 600 }}>Underlying Options Flow Signal:</span>
                  {flowChips.map(fc => {
                    const isSelected = bfFlowFilter === fc.id;
                    return (
                      <button
                        key={fc.id}
                        type="button"
                        onClick={() => setBfFlowFilter(fc.id)}
                        style={{
                          padding: '0.24rem 0.62rem',
                          borderRadius: '6px',
                          border: isSelected ? `1px solid ${fc.color}` : '1px solid rgba(148, 163, 184, 0.22)',
                          background: isSelected ? `${fc.color}22` : 'rgba(2, 6, 23, 0.5)',
                          color: isSelected ? fc.color : '#cbd5e1',
                          fontSize: '0.71rem',
                          fontWeight: isSelected ? 700 : 600,
                          cursor: 'pointer'
                        }}
                      >
                        {fc.label} ({fc.count})
                      </button>
                    );
                  })}
                </div>
              );
            })()}
          </div>
        );
      })()}

      {/* CARDS VIEW */}
      {viewMode === 'cards' && (
        <div className="opt-cards-grid" data-testid="options-cards-grid">
          {loading ? (
            <div style={{ gridColumn: '1 / -1', textAlign: 'center', padding: '2.5rem', color: '#94a3b8' }}>
              Loading Options Intelligence...
            </div>
          ) : paginatedRecords.length === 0 ? (
            <div style={{ gridColumn: '1 / -1', textAlign: 'center', padding: '2.5rem', color: '#94a3b8' }}>
              No equities match the active filter.
            </div>
          ) : (
            paginatedRecords.map((r) => {
              const fb = vannaFeedbackMap[r.ticker];
              const isVannaShow = (r.vanna_rally_regime && r.vanna_rally_regime !== 'NEUTRAL') || activePreset.startsWith('VANNA_');
              return (
                <div
                  key={r.ticker}
                  className="opt-stock-card"
                  onClick={() => handleOpenDeepAnalytics(r.ticker)}
                >
                  <div className="opt-card-head">
                    <div>
                      <span className="opt-card-tkr">{r.ticker}</span>
                      {r.is_live_rth && (
                        <span
                          className="opt-row-live-chip"
                          data-testid="opt-row-live-badge"
                          title={`Live RTH chain updated ${data?.rth_live_meta?.updated_at || ''}`}
                        >
                          LIVE
                        </span>
                      )}
                      <span className="opt-card-px">${r.spot_price.toFixed(2)}</span>
                      {r.day_change_pct != null ? (
                        <span style={{ fontSize: '0.7rem', fontFamily: 'monospace', color: r.day_change_pct >= 0 ? '#10b981' : '#f87171', marginLeft: '6px' }}>
                          {r.day_change_pct >= 0 ? '+' : ''}{Number(r.day_change_pct).toFixed(2)}%
                        </span>
                      ) : r.ret_5d != null ? (
                        <span style={{ fontSize: '0.7rem', fontFamily: 'monospace', color: r.ret_5d >= 0 ? '#10b981' : '#f87171', marginLeft: '6px' }}>
                          5D {r.ret_5d >= 0 ? '+' : ''}{Number(r.ret_5d).toFixed(1)}%
                        </span>
                      ) : null}
                    </div>
                    <span
                      className="signal-pill"
                      style={{
                        background: `${r.signal_color || '#38bdf8'}18`,
                        color: r.signal_color || '#38bdf8',
                        borderColor: `${r.signal_color || '#38bdf8'}44`,
                        fontSize: '0.67rem',
                        padding: '2px 7px',
                      }}
                    >
                      {r.signal_badge}
                    </span>
                  </div>

                  {r.vanna_fuel_pct != null && (
                    <div className="opt-card-fuel-row">
                      <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.68rem', fontFamily: 'monospace' }}>
                        <span style={{ color: r.vanna_rally_color || '#94a3b8', fontWeight: 700 }}>{r.vanna_rally_badge}</span>
                        <span style={{ color: '#cbd5e1' }}>Fuel {r.vanna_fuel_pct}% · IVR {r.iv_rank.toFixed(0)}%</span>
                      </div>
                      <div className="iv-rank-bar-bg">
                        <div className="iv-rank-bar-fill" style={{ width: `${r.vanna_fuel_pct}%`, background: r.vanna_rally_color || '#38bdf8' }} />
                      </div>
                      {r.vanna_rally_regime && r.vanna_rally_regime !== 'NEUTRAL' && (r.vanna_reason_short || r.vanna_rally_desc) && (
                        <div
                          className="vanna-card-reason"
                          data-testid="vanna-card-reason"
                          title={Array.isArray(r.vanna_reasons) ? r.vanna_reasons.join('\n') : (r.vanna_rally_desc || '')}
                        >
                          {r.vanna_reason_short || r.vanna_rally_desc}
                        </div>
                      )}
                    </div>
                  )}

                  <div className="opt-card-metrics">
                    <div>
                      <span>FLOW IMPACT</span>
                      <strong style={{ color: r.flow_impact_color || '#f8fafc' }}>{r.flow_impact_score?.toFixed(0)} · ${formatKMB(r.notional_flow)}</strong>
                    </div>
                    <div>
                      <span>VOL / 5D OI</span>
                      <strong>{r.vol_ratio.toFixed(1)}x · {r.oi_chg_5d_pct >= 0 ? '+' : ''}{r.oi_chg_5d_pct.toFixed(1)}%</strong>
                    </div>
                    <div>
                      <span>CALL / PUT</span>
                      <strong style={{ color: r.call_vol_pct >= 55 ? '#10b981' : '#cbd5e1' }}>{r.call_vol_pct.toFixed(0)}% C (PCR {r.pcr_vol?.toFixed(2)})</strong>
                    </div>
                    <div>
                      <span>25Δ SKEW / cVRP</span>
                      <strong>{r.skew_25d > 0 ? '+' : ''}{r.skew_25d.toFixed(1)}% · {r.clean_vrp != null ? `${r.clean_vrp >= 0 ? '+' : ''}${Number(r.clean_vrp).toFixed(1)}` : '—'}</strong>
                    </div>
                  </div>

                  <div className="opt-card-foot" onClick={(e) => e.stopPropagation()}>
                    <div style={{ display: 'flex', gap: '4px' }}>
                      <button type="button" className="opt-mini-btn amber" onClick={() => handleOpenDeepAnalytics(r.ticker, 'ai_recommendation')}>⚡ AI</button>
                      <button type="button" className="opt-mini-btn cyan" onClick={() => handleOpenDeepAnalytics(r.ticker, 'strike_curve')}>📊 GEX</button>
                      <button type="button" className="opt-mini-btn emerald" onClick={() => onNavigateTab && onNavigateTab('chart', r.ticker)}>📈 Chart</button>
                    </div>
                    {isVannaShow && (
                      <div style={{ display: 'inline-flex', gap: '3px' }}>
                        <button type="button" className={`vanna-fb-btn ${fb?.verdict === 'CONFIRMED_WINNER' ? 'win' : ''}`} onClick={(e) => handleVannaFeedback(e, r, 'CONFIRMED_WINNER')}>👍</button>
                        <button type="button" className={`vanna-fb-btn ${fb?.verdict === 'FALSE_POSITIVE' ? 'fp' : ''}`} onClick={(e) => handleVannaFeedback(e, r, 'FALSE_POSITIVE')}>🚩</button>
                      </div>
                    )}
                  </div>
                </div>
              );
            })
          )}
        </div>
      )}

      {/* HIGH-DENSITY PRO TABLE VIEW */}
      {viewMode === 'table' && (() => {
        const isWallsView = scannerLens === 'walls_confluence' || [
          'PUT_WALL_DEFENSE', 'CALL_WALL_SQUEEZE', 'GAMMA_UNCLENCH',
          'TERM_BACKWARDATION', 'WHALE_STICKY', 'SUPER_CONFLUENCE', 'LIQUID_TICKET'
        ].includes(activePreset);
        const colSpanCount = activePreset === 'BOTTOM_FISHER' ? 9 : isWallsView ? 11 : 8;
        return (
      <div className="screener-table-wrap">
        <table className="options-table compact-pro">
          <thead>
            <tr>
              <th className="sticky-ticker-col">Ticker</th>
              <th>Signal &amp; Regime</th>
              {activePreset === 'BOTTOM_FISHER' && (
                <th>1–3W Stage Progression &amp; Return</th>
              )}
              {isWallsView && (
                <>
                  <th>Dealer Walls &amp; Term</th>
                  <th className="opt-sort-th" onClick={() => setSortBy('confluence_score')}>T+1 Whale &amp; Fusion</th>
                  <th>Executable Ticket</th>
                </>
              )}
              <th className="opt-sort-th" onClick={() => setSortBy('flow_impact_score')}>⚡ Flow &amp; $</th>
              <th className="opt-sort-th" onClick={() => setSortBy('vol_ratio')}>Vol &amp; 5D OI</th>
              <th>Call / Put</th>
              <th className="opt-sort-th" onClick={() => setSortBy('vanna_rally_score')}>IV · VRP · Vanna</th>
              <th className="opt-sort-th" onClick={() => setSortBy('skew_rank')}>Skew &amp; Sweep</th>
              <th>Actions</th>
            </tr>
          </thead>
          <tbody>
            {loading ? (
              <tr>
                <td colSpan={colSpanCount} style={{ textAlign: 'center', padding: '3rem', color: '#94a3b8' }}>
                  <RefreshCw size={24} className="spin-slow" style={{ margin: '0 auto 0.5rem', display: 'block' }} />
                  Loading Options Intelligence across all US stocks...
                </td>
              </tr>
            ) : paginatedRecords.length === 0 ? (
              <tr>
                <td colSpan={colSpanCount} style={{ textAlign: 'center', padding: '3rem', color: '#94a3b8' }}>
                  No equities match the active filter. Try clearing the filter or setting Vol to &quot;All Vol&quot;.
                </td>
              </tr>
            ) : (
              paginatedRecords.map((r) => {
                const isVolHot = r.vol_ratio >= 2.0;
                const isVolElevated = r.vol_ratio >= 1.3 && r.vol_ratio < 2.0;
                const oiUp = r.oi_chg_5d_pct >= 0;
                const bfp = r.bf_progression;

                // Quantitative 30D ATM IV vs 25Δ Skew Directional Bias
                const isBullSkew = r.skew_25d < 0 || r.skew_rank <= 35 || (r.skew_rank <= 50 && r.call_vol_pct >= 60);
                const isBearSkew = r.skew_rank >= 70 || (r.skew_25d >= 4.0 && r.call_vol_pct <= 45);
                const skewBiasLabel = isBullSkew ? '🟢 BULL' : isBearSkew ? '🔴 BEAR' : '⚖️ NEU';
                const skewBiasColor = isBullSkew ? '#10b981' : isBearSkew ? '#ef4444' : '#94a3b8';

                return (
                  <tr 
                    key={r.ticker} 
                    className="clickable-row"
                    onClick={() => handleOpenDeepAnalytics(r.ticker)}
                    title="Click to open Greeks Matrix, Trends & AI Recommendation"
                  >
                    {/* TICKER (Sticky Left) */}
                    <td className="ticker-cell sticky-ticker-col">
                      <div className="ticker-symbol" style={{ display: 'flex', alignItems: 'center', gap: '4px' }}>
                        <span>{r.ticker}</span>
                        {r.is_live_rth && (
                          <span
                            className="opt-row-live-chip"
                            data-testid="opt-row-live-badge"
                            title={`Live RTH chain updated ${data?.rth_live_meta?.updated_at || ''}`}
                          >
                            LIVE
                          </span>
                        )}
                      </div>
                      <div className="ticker-spot">
                        ${r.spot_price.toFixed(2)}
                        {r.day_change_pct != null ? (
                          <span style={{ marginLeft: '5px', color: r.day_change_pct >= 0 ? '#10b981' : '#f87171', fontSize: '0.67rem' }}>
                            {r.day_change_pct >= 0 ? '+' : ''}{Number(r.day_change_pct).toFixed(2)}%
                          </span>
                        ) : r.ret_5d != null ? (
                          <span style={{ marginLeft: '5px', color: r.ret_5d >= 0 ? '#10b981' : '#f87171', fontSize: '0.67rem' }}>
                            5D {r.ret_5d >= 0 ? '+' : ''}{Number(r.ret_5d).toFixed(1)}%
                          </span>
                        ) : null}
                      </div>
                      {r.theme && r.theme !== 'Other' && (
                        <div className="opt-theme-micro" title={`Theme: ${r.theme} | Sector: ${r.sector}`}>
                          {r.theme}
                        </div>
                      )}
                    </td>

                    {/* SIGNAL (Compact max 2 badges + ellipsis) */}
                    <td style={{ maxWidth: '175px' }}>
                      <div style={{ display: 'flex', flexDirection: 'column', gap: '3px', alignItems: 'flex-start' }}>
                        {Array.isArray(r.signal_tags) && r.signal_tags.length > 0 ? (
                          r.signal_tags.slice(0, 2).map((tag, tIdx) => (
                            <div
                              key={tag.key || tag.id || tIdx}
                              className="signal-pill compact"
                              style={{
                                background: `${tag.color}18`,
                                color: tag.color,
                                borderColor: `${tag.color}40`,
                              }}
                              title={tag.desc}
                            >
                              {tag.badge}
                            </div>
                          ))
                        ) : (
                          <div 
                            className="signal-pill compact" 
                            style={{ 
                              background: `${r.signal_color}18`, 
                              color: r.signal_color,
                              borderColor: `${r.signal_color}40`
                            }}
                            title={r.signal_desc}
                          >
                            {r.signal_badge}
                          </div>
                        )}
                      </div>
                      {activePreset !== 'BOTTOM_FISHER' && bfp?.has_1_3w_signal && (
                        <div
                          style={{
                            marginTop: '3px',
                            fontSize: '0.63rem',
                            fontFamily: 'monospace',
                            color: bfp.outcome_color,
                            fontWeight: 700,
                            overflow: 'hidden',
                            textOverflow: 'ellipsis',
                          }}
                          title={bfp.outcome_desc}
                        >
                          🎣 {bfp.week_label}: {bfp.ret_since_signal_pct >= 0 ? '+' : ''}{bfp.ret_since_signal_pct}%
                        </div>
                      )}
                      {!isWallsView && (r.whale_stickiness_status === 'CONFIRMED_OPEN' || (r.confluence_count || 0) >= 2) && (
                        <div style={{ display: 'flex', gap: '3px', flexWrap: 'wrap', marginTop: '3px' }}>
                          {r.whale_stickiness_status === 'CONFIRMED_OPEN' && (
                            <span style={{ fontSize: '0.6rem', padding: '1px 4px', borderRadius: 4, background: 'rgba(251,191,36,0.16)', color: '#fbbf24', border: '1px solid rgba(251,191,36,0.4)' }}>
                              🐋 Sticky {r.whale_stickiness_pct}%
                            </span>
                          )}
                          {(r.confluence_count || 0) >= 2 && (
                            <span style={{ fontSize: '0.6rem', padding: '1px 4px', borderRadius: 4, background: 'rgba(16,185,129,0.16)', color: '#34d399', border: '1px solid rgba(16,185,129,0.4)' }}>
                              🔗 {r.confluence_count}x Fusion
                            </span>
                          )}
                        </div>
                      )}
                    </td>

                    {isWallsView && (
                      <>
                        {/* DEALER WALLS & TERM STRUCTURE */}
                        <td style={{ fontFamily: 'monospace', fontSize: '0.69rem', minWidth: '145px' }}>
                          {r.walls_source === 'LIVE_CHAIN' ? (
                            <div style={{ display: 'flex', flexDirection: 'column', gap: '2px' }}>
                              <div>
                                <span style={{ color: '#34d399' }}>CW ${r.call_wall ?? '—'}</span>
                                {r.call_wall_dist_pct != null && (
                                  <span style={{ color: '#94a3b8' }}> ({r.call_wall_dist_pct >= 0 ? '+' : ''}{r.call_wall_dist_pct}%)</span>
                                )}
                              </div>
                              <div>
                                <span style={{ color: '#f87171' }}>PW ${r.put_wall ?? '—'}</span>
                                {r.put_wall_dist_pct != null && (
                                  <span style={{ color: '#94a3b8' }}> (-{Math.abs(r.put_wall_dist_pct)}%)</span>
                                )}
                              </div>
                              <div style={{ color: '#94a3b8', fontSize: '0.63rem' }}>
                                Flip ${r.gamma_flip ?? '—'} · OpEx {r.opex_gex_pct ?? '—'}%
                                {r.term_slope != null && (
                                  <span style={{ marginLeft: '4px', color: r.term_slope >= 1.15 ? '#f59e0b' : '#38bdf8' }}>
                                    · {r.term_slope}x
                                  </span>
                                )}
                              </div>
                            </div>
                          ) : (
                            <span style={{ color: '#64748b', fontSize: '0.66rem' }}>
                              GEX {r.net_gex >= 0 ? '+' : ''}{Number(r.net_gex || 0).toFixed(1)}M · Pain ${r.max_pain}
                            </span>
                          )}
                        </td>

                        {/* T+1 WHALE STICKINESS & MULTI-ENGINE CONFLUENCE */}
                        <td style={{ maxWidth: '195px' }}>
                          <div style={{ display: 'flex', flexWrap: 'wrap', gap: '3px' }}>
                            {r.whale_stickiness_status && r.whale_stickiness_status !== 'NONE' && (
                              <span
                                style={{
                                  fontSize: '0.62rem', padding: '1px 5px', borderRadius: 4, fontWeight: 700,
                                  background: r.whale_stickiness_status === 'CONFIRMED_OPEN' ? 'rgba(16,185,129,0.18)' : 'rgba(245,158,11,0.15)',
                                  color: r.whale_stickiness_status === 'CONFIRMED_OPEN' ? '#34d399' : '#fbbf24',
                                  border: `1px solid ${r.whale_stickiness_status === 'CONFIRMED_OPEN' ? 'rgba(16,185,129,0.4)' : 'rgba(245,158,11,0.4)'}`,
                                }}
                              >
                                {r.whale_stickiness_label}
                              </span>
                            )}
                            {r.repeat_sweep_days >= 2 && (
                              <span style={{ fontSize: '0.62rem', padding: '1px 5px', borderRadius: 4, background: 'rgba(168,85,247,0.18)', color: '#d8b4fe', border: '1px solid rgba(168,85,247,0.4)' }}>
                                {r.repeat_sweep_days}D Repeat {r.repeat_sweep_side}
                              </span>
                            )}
                            {(r.confluence_badges || []).slice(0, 3).map((b, bi) => (
                              <span key={bi} style={{ fontSize: '0.61rem', padding: '1px 4px', borderRadius: 4, background: 'rgba(56,189,248,0.14)', color: '#7dd3fc', border: '1px solid rgba(56,189,248,0.32)' }}>
                                {b}
                              </span>
                            ))}
                            {!r.confluence_badges?.length && r.whale_stickiness_status === 'NONE' && r.repeat_sweep_days < 2 && (
                              <span style={{ fontSize: '0.64rem', color: '#64748b' }}>—</span>
                            )}
                          </div>
                        </td>

                        {/* EXECUTABLE SPREAD TICKET */}
                        <td style={{ fontFamily: 'monospace', fontSize: '0.67rem', minWidth: '150px' }}>
                          {r.best_spread ? (
                            <div>
                              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '4px' }}>
                                <strong style={{ color: r.best_spread.type === 'CREDIT' ? '#fbbf24' : '#38bdf8' }}>
                                  {r.best_spread.strategy}
                                </strong>
                                <span
                                  style={{
                                    padding: '1px 4px', borderRadius: 3, fontWeight: 800,
                                    background: r.best_spread.liquidity_grade === 'A' ? 'rgba(16,185,129,0.2)' : 'rgba(56,189,248,0.18)',
                                    color: r.best_spread.liquidity_grade === 'A' ? '#34d399' : '#7dd3fc',
                                  }}
                                >
                                  {r.best_spread.liquidity_grade}
                                </span>
                              </div>
                              <div style={{ color: '#e2e8f0' }}>
                                ${r.best_spread.long_strike}/${r.best_spread.short_strike} · {r.best_spread.dte}d
                              </div>
                              <div style={{ color: '#94a3b8' }}>
                                Mid ${r.best_spread.mid} · POP {r.best_spread.pop_pct}%
                              </div>
                            </div>
                          ) : (
                            <span style={{ color: '#64748b' }}>Open modal simulator</span>
                          )}
                        </td>
                      </>
                    )}

                    {/* 1-3W POST-SIGNAL STAGE PROGRESSION & RETURN LADDER (Shown on Sector Bottom-Fisher tab) */}
                    {activePreset === 'BOTTOM_FISHER' && (
                      <td style={{ minWidth: '295px' }}>
                        {bfp ? (
                          <div style={{ display: 'flex', flexDirection: 'column', gap: '4px' }}>
                            <div style={{ display: 'flex', alignItems: 'center', gap: '6px', flexWrap: 'wrap' }}>
                              <span
                                style={{
                                  padding: '2px 7px',
                                  borderRadius: '5px',
                                  background: `${bfp.outcome_color}20`,
                                  border: `1px solid ${bfp.outcome_color}66`,
                                  color: bfp.outcome_color,
                                  fontSize: '0.73rem',
                                  fontWeight: 800,
                                  fontFamily: 'monospace'
                                }}
                                title={bfp.outcome_desc}
                              >
                                {bfp.outcome_badge}
                              </span>
                              <span
                                style={{
                                  fontSize: '0.68rem',
                                  fontFamily: 'monospace',
                                  color: '#cbd5e1',
                                  background: 'rgba(255,255,255,0.06)',
                                  padding: '1px 5px',
                                  borderRadius: '4px'
                                }}
                              >
                                {bfp.week_label} · {bfp.first_signal_date} @ ${bfp.signal_price.toFixed(2)}
                              </span>
                              {bfp.repeat_signals > 1 && (
                                <span
                                  style={{
                                    fontSize: '0.65rem',
                                    fontFamily: 'monospace',
                                    color: '#fbbf24',
                                    background: 'rgba(245, 158, 11, 0.14)',
                                    padding: '1px 5px',
                                    borderRadius: '4px',
                                    fontWeight: 700
                                  }}
                                  title={`Triggered Sector Bottom-Fisher ${bfp.repeat_signals} times in the rolling 30D window`}
                                >
                                  🔥 {bfp.repeat_signals}x Signals
                                </span>
                              )}
                              {bfp.is_oi_unwinding && bfp.oi_status_badge && (
                                <span
                                  style={{
                                    fontSize: '0.65rem',
                                    fontFamily: 'monospace',
                                    color: bfp.oi_status_color || '#f59e0b',
                                    background: 'rgba(245, 158, 11, 0.16)',
                                    border: '1px solid rgba(245, 158, 11, 0.45)',
                                    padding: '1px 6px',
                                    borderRadius: '4px',
                                    fontWeight: 800
                                  }}
                                  title={bfp.oi_status_desc || 'Call Open Interest has contracted materially since signal date (profit-taking / rolling)'}
                                >
                                  {bfp.oi_status_badge}
                                </span>
                              )}
                            </div>

                            {/* 1W / 2W / 3W / Now Return Ladder */}
                            <div style={{ display: 'flex', alignItems: 'center', gap: '5px', flexWrap: 'wrap', fontFamily: 'monospace', fontSize: '0.69rem' }}>
                              <span style={{ color: bfp.ret_1w_pct !== null ? (bfp.ret_1w_pct >= 0 ? '#10b981' : '#f87171') : '#64748b' }}>
                                1W: {bfp.ret_1w_pct !== null ? `${bfp.ret_1w_pct >= 0 ? '+' : ''}${bfp.ret_1w_pct.toFixed(1)}%` : '—'}
                              </span>
                              <span style={{ color: '#475569' }}>|</span>
                              <span style={{ color: bfp.ret_2w_pct !== null ? (bfp.ret_2w_pct >= 0 ? '#10b981' : '#f87171') : '#64748b' }}>
                                2W: {bfp.ret_2w_pct !== null ? `${bfp.ret_2w_pct >= 0 ? '+' : ''}${bfp.ret_2w_pct.toFixed(1)}%` : '—'}
                              </span>
                              <span style={{ color: '#475569' }}>|</span>
                              <span style={{ color: bfp.ret_3w_pct !== null ? (bfp.ret_3w_pct >= 0 ? '#10b981' : '#f87171') : '#64748b' }}>
                                3W: {bfp.ret_3w_pct !== null ? `${bfp.ret_3w_pct >= 0 ? '+' : ''}${bfp.ret_3w_pct.toFixed(1)}%` : '—'}
                              </span>
                              <span style={{ color: '#475569' }}>|</span>
                              <strong style={{ color: bfp.ret_since_signal_pct >= 0 ? '#10b981' : '#f87171' }}>
                                Now: {bfp.ret_since_signal_pct >= 0 ? '+' : ''}{bfp.ret_since_signal_pct.toFixed(1)}%
                              </strong>
                              <span style={{ color: '#38bdf8' }} title="Maximum Favorable Excursion (Peak Gain in 1–3W after signal)">
                                (Peak: +{bfp.max_gain_pct.toFixed(1)}%)
                              </span>
                            </div>

                            {/* Moving Average & Call OI Persistence Strip */}
                            <div style={{ fontSize: '0.66rem', color: '#94a3b8', fontFamily: 'monospace', display: 'flex', gap: '6px', flexWrap: 'wrap' }}>
                              <span style={{ color: bfp.dist_to_sma50_pct >= 0 ? '#34d399' : '#94a3b8' }}>
                                vs 50-SMA (${bfp.curr_sma50}): {bfp.dist_to_sma50_pct >= 0 ? '+' : ''}{bfp.dist_to_sma50_pct}%
                              </span>
                              <span>·</span>
                              <span
                                style={{ color: bfp.call_oi_chg_since_sig_pct >= 0 ? '#10b981' : '#f59e0b', fontWeight: bfp.is_oi_unwinding ? 800 : 400 }}
                                title={bfp.oi_status_desc}
                              >
                                Call OI Δ: {bfp.call_oi_chg_since_sig_pct >= 0 ? '+' : ''}{bfp.call_oi_chg_since_sig_pct}% {bfp.is_oi_unwinding ? '(Unwinding)' : ''}
                              </span>
                              <span>·</span>
                              <span title="Pre-signal 10-day structural low invalidation level">
                                Pivot Stop: ${bfp.sig_pivot_low.toFixed(2)}
                              </span>
                            </div>
                          </div>
                        ) : (
                          <span style={{ fontSize: '0.73rem', color: '#64748b' }}>New Today (0d)</span>
                        )}
                      </td>
                    )}

                    {/* FLOW IMPACT & NOTIONAL */}
                    <td>
                      <div className="flow-impact-cell">
                        <div style={{ display: 'flex', alignItems: 'center', gap: '5px' }}>
                          <span 
                            className={`flow-score-badge badge-${(r.flow_impact_level || 'NORMAL').toLowerCase()}`}
                            style={{ 
                              background: `${r.flow_impact_color || '#94a3b8'}18`, 
                              color: r.flow_impact_color || '#94a3b8',
                              borderColor: `${r.flow_impact_color || '#94a3b8'}55`,
                              fontSize: '0.68rem',
                              padding: '1px 5px',
                            }}
                            title={r.flow_implication}
                          >
                            ⚡ {r.flow_impact_score?.toFixed(0) || '0'}
                          </span>
                          <span className="flow-notional-val" style={{ fontSize: '0.73rem' }}>
                            ${formatKMB(r.notional_flow)}
                          </span>
                        </div>
                        <div 
                          className="flow-delta-val" 
                          style={{ color: (r.net_delta_flow || 0) >= 0 ? '#10b981' : '#f87171', fontSize: '0.68rem' }}
                          title={`Net Directional Delta Flow: ${(r.net_delta_flow || 0) >= 0 ? 'Call Delta Buying Demand' : 'Put Delta Downside Demand'}`}
                        >
                          {formatSignedCompact(r.net_delta_flow || 0, true)} Δ
                          {r.flow_imbalance_ratio > 1.2 && (
                            <span className="flow-ratio-tag"> ({r.flow_imbalance_ratio > 99 ? '99+' : r.flow_imbalance_ratio}x)</span>
                          )}
                        </div>
                      </div>
                    </td>

                    {/* MERGED VOL & 5D OI TREND */}
                    <td>
                      <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
                        <span className={`vol-ratio-badge ${isVolHot ? 'hot' : isVolElevated ? 'elevated' : ''}`} style={{ fontSize: '0.71rem', padding: '1px 5px' }}>
                          {r.vol_ratio.toFixed(1)}x
                        </span>
                        <span style={{ fontSize: '0.68rem', color: '#94a3b8', fontFamily: 'monospace' }}>
                          {(r.total_vol / 1000).toFixed(1)}k
                        </span>
                      </div>
                      <div style={{ display: 'flex', alignItems: 'center', gap: '5px', marginTop: '3px' }}>
                        <Sparkline 
                          data={r.oi_sparkline} 
                          color={oiUp ? '#10b981' : '#ef4444'} 
                          width={52} 
                          height={16} 
                        />
                        <span style={{ fontSize: '0.67rem', fontFamily: 'monospace', fontWeight: 700, color: oiUp ? '#10b981' : '#ef4444' }}>
                          {oiUp ? '+' : ''}{r.oi_chg_5d_pct.toFixed(1)}%
                        </span>
                      </div>
                    </td>

                    {/* CALL / PUT FLOW */}
                    <td>
                      <div style={{ fontSize: '0.71rem', fontWeight: 700, fontFamily: 'monospace' }}>
                        <span style={{ color: '#10b981' }}>{r.call_vol_pct.toFixed(0)}%C</span>
                        {' / '}
                        <span style={{ color: '#ef4444' }}>{(100 - r.call_vol_pct).toFixed(0)}%P</span>
                      </div>
                      <div className="call-put-split-bar" style={{ width: '76px', marginTop: '3px' }}>
                        <div className="call-bar-fill" style={{ width: `${r.call_vol_pct}%` }} />
                        <div className="put-bar-fill" style={{ width: `${100 - r.call_vol_pct}%` }} />
                      </div>
                      <div style={{ fontSize: '0.62rem', color: '#64748b', fontFamily: 'monospace', marginTop: '2px' }}>
                        PCR {r.pcr_vol?.toFixed(2) ?? '—'}
                      </div>
                    </td>

                    {/* 52W IV RANK · IV PERCENTILE · CLEAN VRP */}
                    <td>
                      <div
                        className="iv-rank-wrap"
                        title={`52W IVR ${r.iv_rank.toFixed(1)}% | 52W IVP ${(r.iv_percentile ?? r.iv_rank).toFixed(1)}% (${r.iv_source_mode || 'HYBRID'}) · ${r.iv_history_days || 30}D Empirical IVR ${r.iv_rank_short ?? r.iv_rank}% · 52W Range ${r.iv_52w_low ?? '—'}–${r.iv_52w_high ?? '—'}%`}
                      >
                        <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.73rem', fontFamily: 'monospace' }}>
                          <span style={{ fontWeight: 700, color: r.iv_rank > 70 ? '#c084fc' : r.iv_rank < 30 ? '#38bdf8' : '#cbd5e1' }}>
                            IVR {r.iv_rank.toFixed(0)}%
                          </span>
                          <span style={{ color: '#94a3b8' }}>IVP {(r.iv_percentile ?? r.iv_rank).toFixed(0)}%</span>
                        </div>
                        <div className="iv-rank-bar-bg">
                          <div 
                            className="iv-rank-bar-fill" 
                            style={{ 
                              width: `${r.iv_rank}%`,
                              background: r.iv_rank > 70 ? '#c084fc' : r.iv_rank < 30 ? '#38bdf8' : '#10b981'
                            }} 
                          />
                        </div>
                        <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.64rem', fontFamily: 'monospace', marginTop: '2px', color: '#94a3b8' }}>
                          <span>IV {r.atm_iv_30d.toFixed(0)}%</span>
                          {r.iv_52w_low != null && r.iv_52w_high != null && (
                            <span style={{ color: '#64748b' }}>52W {r.iv_52w_low}–{r.iv_52w_high}</span>
                          )}
                        </div>
                        {r.hv_20d != null && (
                          <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.66rem', fontFamily: 'monospace', marginTop: '2px', color: '#94a3b8' }}>
                            <span>HV20 {Number(r.hv_20d).toFixed(0)}%</span>
                            {r.clean_vrp != null && (
                              <span style={{ fontWeight: 700, color: r.clean_vrp >= 8 ? '#fcd34d' : r.clean_vrp <= -4 ? '#6ee7b7' : '#cbd5e1' }}>
                                cVRP {r.clean_vrp >= 0 ? '+' : ''}{Number(r.clean_vrp).toFixed(1)}
                              </span>
                            )}
                          </div>
                        )}
                        {(r.event_vol_regime && r.event_vol_regime !== 'FAIR_VOL' || (r.earnings_days != null && r.earnings_days >= 0 && r.earnings_days <= 14)) && (
                          <div style={{ display: 'flex', alignItems: 'center', gap: '4px', flexWrap: 'wrap', marginTop: '3px' }}>
                            {r.event_vol_regime && r.event_vol_regime !== 'FAIR_VOL' && (
                              <span
                                className="ev-kink-badge"
                                style={{
                                  background: `${r.event_vol_color || '#94a3b8'}22`,
                                  color: r.event_vol_color || '#cbd5e1',
                                  borderColor: `${r.event_vol_color || '#94a3b8'}55`,
                                }}
                                title={`Raw VRP: ${r.raw_vrp ?? '—'} pts · Clean IV: ${r.clean_iv ?? r.atm_iv_30d}% · Clean VRP: ${r.clean_vrp ?? '—'} pts`}
                              >
                                {r.event_vol_badge}
                              </span>
                            )}
                            {r.earnings_days != null && r.earnings_days >= 0 && r.earnings_days <= 14 && (
                              <span className="ev-earn-chip" title={`Upcoming earnings on ${r.earnings_date || ''}`}>
                                📅 {r.earnings_days}d
                              </span>
                            )}
                          </div>
                        )}
                        {r.vanna_rally_regime && r.vanna_rally_regime !== 'NEUTRAL' && (
                          <div style={{ marginTop: '3px' }}>
                            <span
                              className="vanna-row-pill"
                              style={{
                                background: `${r.vanna_rally_color || '#10b981'}1d`,
                                color: r.vanna_rally_color || '#10b981',
                                borderColor: `${r.vanna_rally_color || '#10b981'}55`,
                              }}
                              title={Array.isArray(r.vanna_reasons) && r.vanna_reasons.length > 0 ? r.vanna_reasons.join('\n') : `Vanna Fuel Remaining: ${r.vanna_fuel_pct}% | Composite: ${r.vanna_rally_score}%`}
                            >
                              {r.vanna_rally_badge}
                            </span>
                            {(r.vanna_reason_short || r.vanna_rally_desc) && (
                              <div
                                className="vanna-row-reason"
                                data-testid="vanna-row-reason"
                                title={Array.isArray(r.vanna_reasons) && r.vanna_reasons.length > 0 ? r.vanna_reasons.join('\n') : (r.vanna_rally_desc || '')}
                              >
                                {r.vanna_reason_short || r.vanna_rally_desc}
                              </div>
                            )}
                          </div>
                        )}
                      </div>
                    </td>

                    {/* MERGED 30D SKEW & TOP UNUSUAL SWEEP */}
                    <td>
                      <div style={{ display: 'flex', alignItems: 'center', gap: '4px', fontFamily: 'monospace' }}>
                        <span style={{ fontSize: '0.7rem', fontWeight: 700, color: r.skew_rank >= 70 ? '#ef4444' : r.skew_rank <= 30 ? '#10b981' : '#cbd5e1' }}>
                          {r.skew_25d > 0 ? '+' : ''}{r.skew_25d.toFixed(1)}%
                        </span>
                        <span
                          style={{
                            fontSize: '0.61rem',
                            fontWeight: 800,
                            padding: '1px 4px',
                            borderRadius: '3px',
                            background: `${skewBiasColor}18`,
                            border: `1px solid ${skewBiasColor}55`,
                            color: skewBiasColor,
                          }}
                          title={`30D Skew Rank: ${r.skew_rank.toFixed(0)}%`}
                        >
                          {skewBiasLabel}
                        </span>
                      </div>
                      {r.top_unusual_contract ? (
                        <div style={{ fontSize: '0.66rem', fontFamily: 'monospace', marginTop: '3px' }}>
                          <span style={{ color: r.top_unusual_contract.type === 'CALL' ? '#10b981' : '#ef4444', fontWeight: 700 }}>
                            {r.top_unusual_contract.type[0]} ${r.top_unusual_contract.strike}
                          </span>
                          <span style={{ color: '#f59e0b', marginLeft: '4px' }}>
                            {r.top_unusual_contract.vol_oi_ratio}x
                          </span>
                        </div>
                      ) : (
                        <div style={{ color: '#64748b', fontSize: '0.64rem', marginTop: '3px' }}>No sweep</div>
                      )}
                    </td>

                    {/* COMPACT ICON-FIRST ACTIONS + VANNA FEEDBACK */}
                    <td>
                      <div style={{ display: 'flex', gap: '4px', alignItems: 'center' }} onClick={(e) => e.stopPropagation()}>
                        <button 
                          className="opt-mini-btn amber"
                          onClick={() => handleOpenDeepAnalytics(r.ticker, 'ai_recommendation')}
                          title="Plot Greeks, Multi-Parameter Trends & AI Recommendations"
                        >
                          ⚡ AI
                        </button>
                        <button 
                          className="opt-mini-btn cyan"
                          onClick={() => handleOpenDeepAnalytics(r.ticker, 'strike_curve')}
                          title="Instant Strike GEX & DEX Curve"
                        >
                          📊 GEX
                        </button>
                        <button 
                          className="opt-mini-btn emerald"
                          onClick={() => onNavigateTab && onNavigateTab('chart', r.ticker)}
                          title="Open Institutional Full Chart & GEX Surface"
                        >
                          📈
                        </button>
                        {(r.vanna_rally_regime && r.vanna_rally_regime !== 'NEUTRAL' || activePreset === 'VANNA_RALLY' || activePreset === 'VANNA_CRUISING' || activePreset === 'VANNA_EXHAUSTED') && (() => {
                          const fb = vannaFeedbackMap[r.ticker];
                          return (
                            <div style={{ display: 'inline-flex', gap: '2px' }}>
                              <button
                                type="button"
                                className={`vanna-fb-btn ${fb?.verdict === 'CONFIRMED_WINNER' ? 'win' : ''}`}
                                onClick={(e) => handleVannaFeedback(e, r, 'CONFIRMED_WINNER')}
                                title="Confirm Vanna-Fueled Rally Winner"
                              >
                                👍
                              </button>
                              <button
                                type="button"
                                className={`vanna-fb-btn ${fb?.verdict === 'FALSE_POSITIVE' ? 'fp' : ''}`}
                                onClick={(e) => handleVannaFeedback(e, r, 'FALSE_POSITIVE')}
                                title="Flag False Positive in Vanna Rally Scanner"
                              >
                                🚩
                              </button>
                            </div>
                          );
                        })()}
                        {isWallsView && (() => {
                          const fb = setupFeedbackMap[r.ticker];
                          return (
                            <div style={{ display: 'inline-flex', gap: '2px' }}>
                              <button
                                type="button"
                                className={`opt-fb-btn win ${fb === 'CONFIRMED_WINNER' ? 'active' : ''}`}
                                onClick={(e) => handleSetupFeedback(e, r, 'CONFIRMED_WINNER')}
                                title="Confirm Winner for Walk-Forward Calibration"
                              >
                                ✓
                              </button>
                              <button
                                type="button"
                                className={`opt-fb-btn fp ${fb === 'FALSE_POSITIVE' ? 'active' : ''}`}
                                onClick={(e) => handleSetupFeedback(e, r, 'FALSE_POSITIVE')}
                                title="Flag False Positive"
                              >
                                ✗
                              </button>
                            </div>
                          );
                        })()}
                      </div>
                    </td>
                  </tr>
                );
              })
            )}
          </tbody>
        </table>
      </div>
        );
      })()}

      {/* PAGINATION BAR */}
      {filteredRecords.length > 0 && (
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', padding: '0.75rem 1rem', background: 'rgba(15, 23, 42, 0.6)', borderRadius: 8, border: '1px solid rgba(255,255,255,0.06)' }}>
          <div style={{ fontSize: '0.8rem', color: '#94a3b8' }}>
            Showing <strong>{((currentPage - 1) * pageSize) + 1}</strong> - <strong>{Math.min(currentPage * pageSize, filteredRecords.length)}</strong> of <strong>{filteredRecords.length}</strong> equities
          </div>
          <div style={{ display: 'flex', gap: '0.5rem', alignItems: 'center' }}>
            <button 
              className="action-btn"
              disabled={currentPage <= 1}
              onClick={() => setCurrentPage(p => Math.max(1, p - 1))}
              style={{ opacity: currentPage <= 1 ? 0.4 : 1 }}
            >
              <ChevronLeft size={16} /> Previous
            </button>
            <span style={{ fontSize: '0.8rem', color: '#cbd5e1', padding: '0 0.5rem', fontFamily: 'monospace' }}>
              Page {currentPage} of {totalPages}
            </span>
            <button 
              className="action-btn"
              disabled={currentPage >= totalPages}
              onClick={() => setCurrentPage(p => Math.min(totalPages, p + 1))}
              style={{ opacity: currentPage >= totalPages ? 0.4 : 1 }}
            >
              Next <ChevronRight size={16} />
            </button>
          </div>
        </div>
      )}

      {/* DEEP OPTIONS INTELLIGENCE & AI RECOMMENDATION MODAL */}
      {selectedTicker && (
        <div className="options-modal-overlay" onClick={() => setSelectedTicker(null)}>
          <div className="options-modal-content wide-modal" onClick={(e) => e.stopPropagation()}>
            {/* MODAL HEADER */}
            <div className="modal-header">
              <div className="modal-title-left">
                <h3>${selectedTicker} Institutional Options Terminal</h3>
                {deepAnalytics?.spot_price && (
                  <span className="spot-tag">
                    ${deepAnalytics.spot_price.toFixed(2)}
                  </span>
                )}
                {deepAnalytics?.ai_recommendation && (
                  <span 
                    className="ai-conviction-pill"
                    style={{
                      background: deepAnalytics.ai_recommendation.conviction_score >= 80 ? 'rgba(16, 185, 129, 0.2)' : 'rgba(56, 189, 248, 0.2)',
                      color: deepAnalytics.ai_recommendation.conviction_score >= 80 ? '#10b981' : '#38bdf8',
                      border: `1px solid ${deepAnalytics.ai_recommendation.conviction_score >= 80 ? '#10b981' : '#38bdf8'}60`
                    }}
                  >
                    <Award size={13} /> {deepAnalytics.ai_recommendation.conviction_score}/100 Conviction
                  </span>
                )}
              </div>
              <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                <div style={{ display: 'flex', alignItems: 'center', background: 'rgba(255,255,255,0.06)', borderRadius: '6px', padding: '2px 6px', border: '1px solid rgba(255,255,255,0.08)' }}>
                  <button 
                    onClick={() => navigateTicker(-1)}
                    title="Previous Stock (Preserves Tab)"
                    style={{ background: 'none', border: 'none', color: '#94a3b8', cursor: 'pointer', padding: '3px 5px', display: 'flex', alignItems: 'center' }}
                  >
                    <ChevronLeft size={16} />
                  </button>
                  <span style={{ fontSize: '11px', color: '#64748b', padding: '0 4px', fontFamily: 'monospace', userSelect: 'none' }}>
                    SWITCH
                  </span>
                  <button 
                    onClick={() => navigateTicker(1)}
                    title="Next Stock (Preserves Tab)"
                    style={{ background: 'none', border: 'none', color: '#94a3b8', cursor: 'pointer', padding: '3px 5px', display: 'flex', alignItems: 'center' }}
                  >
                    <ChevronRight size={16} />
                  </button>
                </div>
                <button 
                  className="modal-action-btn" 
                  onClick={() => {
                    if (selectedTicker) {
                      delete analyticsCache.current[selectedTicker];
                      handleOpenDeepAnalytics(selectedTicker, modalTab, true);
                    }
                  }}
                  title="Force refresh live options data"
                >
                  <RefreshCw size={14} className={loadingAnalytics ? 'spin-slow' : ''} />
                </button>
                <button className="modal-close-btn" onClick={() => setSelectedTicker(null)}>
                  <X size={20} />
                </button>
              </div>
            </div>

            <div className="modal-body">
              {loadingAnalytics && !deepAnalytics ? (
                <div style={{ textAlign: 'center', padding: '4rem', color: '#94a3b8' }}>
                  <RefreshCw size={32} className="spin-slow" style={{ margin: '0 auto 1rem', display: 'block', color: '#38bdf8' }} />
                  Synthesizing real-time CBOE Greeks, 30-day volatility surface, and AI Playbook for ${selectedTicker}...
                </div>
              ) : analyticsError && !deepAnalytics ? (
                <div style={{ textAlign: 'center', padding: '4rem', color: '#94a3b8', background: 'rgba(239, 68, 68, 0.05)', borderRadius: '12px', border: '1px solid rgba(239, 68, 68, 0.2)', margin: '1rem' }}>
                  <AlertTriangle size={36} style={{ margin: '0 auto 1rem', display: 'block', color: '#ef4444' }} />
                  <h4 style={{ color: '#f87171', margin: '0 0 0.5rem 0', fontSize: '1.1rem' }}>Options Intelligence Synthesis Failed</h4>
                  <p style={{ maxWidth: '500px', margin: '0 auto 1.5rem', fontSize: '0.85rem', color: '#cbd5e1' }}>
                    {analyticsError}
                  </p>
                  <button 
                    className="action-btn"
                    onClick={() => handleOpenDeepAnalytics(selectedTicker)}
                    style={{ background: '#38bdf8', color: '#0f172a', fontWeight: 600, padding: '0.5rem 1.25rem' }}
                  >
                    <RefreshCw size={14} style={{ marginRight: '6px' }} /> Retry Analysis
                  </button>
                </div>
              ) : (
                <>
                  {loadingAnalytics && (
                    <div style={{ height: '3px', background: 'linear-gradient(90deg, #38bdf8, #00E676, #38bdf8)', backgroundSize: '200% 100%', animation: 'sweep 1.5s infinite linear', marginBottom: '8px', borderRadius: 2 }} />
                  )}
                  {/* MODAL NAVIGATION TABS */}
                  <div className="modal-tabs-nav">
                    <button 
                      className={`modal-tab-btn ${modalTab === 'ai_recommendation' ? 'active' : ''}`}
                      onClick={() => setModalTab('ai_recommendation')}
                    >
                      <Zap size={14} /> AI Recommendation
                    </button>
                    <button 
                      className={`modal-tab-btn ${modalTab === 'greeks_matrix' ? 'active' : ''}`}
                      onClick={() => setModalTab('greeks_matrix')}
                    >
                      <Activity size={14} /> Greek Trend Badges
                    </button>
                    <button 
                      className={`modal-tab-btn ${modalTab === 'trends_30d' ? 'active' : ''}`}
                      onClick={() => setModalTab('trends_30d')}
                    >
                      <TrendingUp size={14} /> 30-Day Multi-Parameter Trends
                    </button>
                    <button 
                      className={`modal-tab-btn ${modalTab === 'strike_curve' ? 'active' : ''}`}
                      onClick={() => setModalTab('strike_curve')}
                    >
                      <BarChart2 size={14} /> Strike GEX & DEX Curve
                    </button>
                    <button 
                      className={`modal-tab-btn ${modalTab === 'term_structure' ? 'active' : ''}`}
                      onClick={() => setModalTab('term_structure')}
                    >
                      <Layers size={14} /> Term Structure
                    </button>
                    <button 
                      className={`modal-tab-btn ${modalTab === 'unusual' ? 'active' : ''}`}
                      onClick={() => setModalTab('unusual')}
                    >
                      <Flame size={14} /> Whale Sweeps ({deepAnalytics?.unusual_contracts?.length || 0})
                    </button>
                    <button 
                      className={`modal-tab-btn ${modalTab === 'pnl_simulator' ? 'active' : ''}`}
                      onClick={() => setModalTab('pnl_simulator')}
                    >
                      🎛️ P&amp;L &amp; IV Simulator
                    </button>
                  </div>

                  {/* TAB 1: AI OPTIONS RECOMMENDATION */}
                  {modalTab === 'ai_recommendation' && deepAnalytics?.ai_recommendation && (() => {
                    const ai = deepAnalytics.ai_recommendation;
                    const gm = deepAnalytics.greeks_matrix || {};
                    const vega = gm.vega_volatility || {};
                    const eqCtx = deepAnalytics.equity_context || {};
                    const brk = ai.conviction_breakdown || null;
                    const empCal = ai.empirical_calibration || vega.empirical_calibration || null;
                    const biasUpper = String(ai.bias || '').toUpperCase();
                    const isBull = biasUpper.includes('BULL') || biasUpper.includes('LONG');
                    const isBear = biasUpper.includes('BEAR') || biasUpper.includes('SHORT');
                    return (
                      <div className="ai-rec-container">
                        <div className="ai-hero-card">
                          <div className="ai-hero-top">
                            <div className="ai-hero-title-wrap">
                              <span className="ai-bias-badge" style={{
                                background: isBull ? 'rgba(16, 185, 129, 0.2)' : isBear ? 'rgba(239, 68, 68, 0.2)' : 'rgba(56, 189, 248, 0.2)',
                                color: isBull ? '#10b981' : isBear ? '#f87171' : '#38bdf8',
                                border: `1px solid ${isBull ? '#10b981' : isBear ? '#ef4444' : '#38bdf8'}60`
                              }}>
                                {ai.bias}
                              </span>
                              <h2>{ai.title}</h2>
                            </div>
                            <div className="ai-conviction-box">
                              <span className="conv-lbl">Calibrated Conviction</span>
                              <div className="conv-val-row">
                                <span className="conv-num" style={{ color: ai.conviction_score >= 70 ? '#10b981' : ai.conviction_score >= 52 ? '#f59e0b' : '#f87171' }}>
                                  {ai.conviction_score}
                                </span>
                                <span className="conv-denom">/ 100</span>
                              </div>
                            </div>
                          </div>

                          {deepAnalytics.event_volatility?.event_kink_detected && (() => {
                            const ev = deepAnalytics.event_volatility;
                            return (
                              <div className="event-kink-guardrail-banner">
                                <div className="ekgb-header">
                                  <span className="ekgb-title">
                                    ⚡ Event Volatility Kink Guardrail ({ev.event_vol_badge})
                                  </span>
                                  <div className="ekgb-pills">
                                    <span>Kink: <strong>+{ev.event_kink_pts} vol pts</strong></span>
                                    <span>1D Jump (1σ): <strong>&plusmn;{ev.implied_event_move_1s_pct}%</strong></span>
                                    <span>Straddle: <strong>&plusmn;{ev.implied_event_straddle_pct}%</strong></span>
                                    <span>Event Var Share: <strong>{ev.event_variance_share_pct}%</strong></span>
                                    {ev.clean_vrp_spread != null && (
                                      <span>Raw vs Clean VRP: <strong>{ev.raw_vrp_spread >= 0 ? '+' : ''}{ev.raw_vrp_spread}</strong> vs <strong style={{ color: '#38bdf8' }}>{ev.clean_vrp_spread >= 0 ? '+' : ''}{ev.clean_vrp_spread}</strong></span>
                                    )}
                                  </div>
                                </div>
                                {ev.event_vol_warning && (
                                  <div className="ekgb-body">{ev.event_vol_warning}</div>
                                )}
                              </div>
                            );
                          })()}

                          {ai.conflict_warning && (
                            <div style={{
                              display: 'flex',
                              alignItems: 'center',
                              gap: '0.55rem',
                              padding: '0.55rem 0.85rem',
                              borderRadius: '8px',
                              background: 'rgba(245, 158, 11, 0.12)',
                              border: '1px solid rgba(245, 158, 11, 0.45)',
                              color: '#fde68a',
                              fontSize: '0.79rem',
                              lineHeight: 1.4
                            }}>
                              <AlertTriangle size={16} color="#f59e0b" style={{ flexShrink: 0 }} />
                              <div>
                                <strong style={{ color: '#fbbf24' }}>Signal Divergence Notice: </strong>
                                {ai.conflict_warning}
                              </div>
                            </div>
                          )}

                          {/* BALANCED 4x2 QUANT PLAYBOOK GRID */}
                          <div className="ai-roadmap-grid">
                            <div className="roadmap-chip">
                              <span className="chip-lbl">Recommended Strategy</span>
                              <span className="chip-val highlight">{ai.strategy}</span>
                            </div>
                            <div className="roadmap-chip">
                              <span className="chip-lbl">Listed Contract Spec</span>
                              <span className="chip-val font-mono">{ai.options_spec}</span>
                            </div>
                            <div className="roadmap-chip">
                              <span className="chip-lbl">Ideal Entry Corridor</span>
                              <span className="chip-val font-mono">{ai.entry_range || `$${Number(ai.ideal_entry || 0).toFixed(2)}`}</span>
                            </div>
                            <div className="roadmap-chip">
                              <span className="chip-lbl">Stop Loss / Invalidation</span>
                              <span className="chip-val font-mono" style={{ color: '#f87171' }}>${Number(ai.stop_loss || 0).toFixed(2)}</span>
                            </div>
                            <div className="roadmap-chip">
                              <span className="chip-lbl">Primary Profit Target</span>
                              <span className="chip-val font-mono" style={{ color: '#10b981' }}>${Number(ai.target_primary || 0).toFixed(2)}</span>
                            </div>
                            <div className="roadmap-chip">
                              <span className="chip-lbl">R:R &amp; BS Probability</span>
                              <span className="chip-val font-mono" style={{ color: '#fbbf24' }}>
                                {ai.risk_reward}
                                {ai.prob_of_profit_pct != null && (
                                  <span style={{ display: 'block', fontSize: '0.73rem', color: '#38bdf8', fontWeight: 600, marginTop: '2px' }}>
                                    POP {ai.prob_of_profit_pct}% · Touch {ai.prob_of_touch_pct}%
                                  </span>
                                )}
                              </span>
                            </div>
                            <div className="roadmap-chip">
                              <span className="chip-lbl">Clean vs Raw VRP Edge</span>
                              <span className="chip-val font-mono" style={{ color: vega.event_vol_color || vega.vrp_color || '#38bdf8', fontSize: '0.80rem' }}>
                                IV {vega.atm_iv_pct}% (Clean {vega.clean_iv_pct ?? vega.atm_iv_pct}%) vs HV20 {vega.hv_20d ?? '—'}%
                                <span style={{ display: 'block', fontSize: '0.70rem', color: '#cbd5e1', fontWeight: 600, marginTop: '2px' }}>
                                  Clean VRP {vega.clean_vrp_spread != null ? `${vega.clean_vrp_spread >= 0 ? '+' : ''}${vega.clean_vrp_spread}` : '—'} · Raw {vega.vrp_spread != null ? `${vega.vrp_spread >= 0 ? '+' : ''}${vega.vrp_spread}` : '—'}
                                  {vega.event_kink_pts > 0 ? ` · ⚡ Kink +${vega.event_kink_pts}pt` : ''}
                                </span>
                              </span>
                            </div>
                            <div className="roadmap-chip">
                              <span className="chip-lbl">Equity Stage &amp; Horizon</span>
                              <span className="chip-val" style={{ color: eqCtx.stage_color || '#cbd5e1', fontSize: '0.82rem' }}>
                                {eqCtx.stage_code || ai.stage_alignment || 'Stage 1'} ({eqCtx.trend_bias || ai.trend_bias || 'NEUTRAL'})
                                <span style={{ display: 'block', fontSize: '0.71rem', color: '#94a3b8', fontWeight: 500, marginTop: '2px' }}>
                                  {ai.expected_holding}
                                </span>
                              </span>
                            </div>
                          </div>

                          {/* 5-PILLAR CONVICTION & ZERO-LOOKAHEAD CALIBRATION STRIP */}
                          {(brk || empCal) && (
                            <div style={{
                              display: 'flex',
                              flexDirection: 'column',
                              gap: '0.45rem',
                              padding: '0.65rem 0.85rem',
                              borderRadius: '8px',
                              background: 'rgba(2, 6, 23, 0.55)',
                              border: '1px solid rgba(56, 189, 248, 0.18)',
                              fontSize: '0.74rem'
                            }}>
                              {brk && (
                                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.5rem' }}>
                                  <span style={{ color: '#94a3b8', fontWeight: 700, textTransform: 'uppercase', fontSize: '0.69rem' }}>
                                    5-Pillar Conviction Breakdown:
                                  </span>
                                  <div style={{ display: 'flex', gap: '0.6rem', flexWrap: 'wrap', fontFamily: 'monospace', color: '#e2e8f0' }}>
                                    <span>GEX <strong>{brk.gex_regime}/25</strong></span>
                                    <span>Flow <strong>{brk.order_flow}/25</strong></span>
                                    <span>VRP <strong>{brk.vrp_edge}/20</strong></span>
                                    <span>Stage <strong>{brk.stage_alignment}/20</strong></span>
                                    <span>Liq <strong>{brk.liquidity_pace}/10</strong></span>
                                    {brk.conflict_penalty < 0 && (
                                      <span style={{ color: '#f59e0b' }}>Conflict <strong>{brk.conflict_penalty}</strong></span>
                                    )}
                                  </div>
                                </div>
                              )}
                              {empCal && (
                                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.5rem', color: '#94a3b8', borderTop: brk ? '1px dashed rgba(255,255,255,0.08)' : 'none', paddingTop: brk ? '0.4rem' : 0 }}>
                                  <span>
                                    <strong style={{ color: '#38bdf8' }}>OOS Regime Backtest ({empCal.cohort_label}):</strong> {empCal.summary_note}
                                  </span>
                                  <span style={{ fontFamily: 'monospace', color: '#cbd5e1', whiteSpace: 'nowrap' }}>
                                    Med |5D Move|: {empCal.gex_median_5d_move_pct}% · 1σ Hold: {empCal.inside_1sigma_5d_pct}%
                                  </span>
                                </div>
                              )}
                            </div>
                          )}

                          {/* OPTION FLOW MARKET IMPACT ANALYSIS CARD */}
                          {deepAnalytics.flow_impact && (
                            <div className="flow-impact-modal-card" style={{ marginBottom: 0 }}>
                              <div className="flow-impact-modal-header">
                                <div className="impact-title-group">
                                  <Zap size={17} color="#f59e0b" />
                                  <span className="impact-heading">Option Flow Market Impact Analysis</span>
                                  <span 
                                    className="impact-level-pill"
                                    style={{
                                      background: `${deepAnalytics.flow_impact.color}22`,
                                      color: deepAnalytics.flow_impact.color,
                                      borderColor: `${deepAnalytics.flow_impact.color}60`
                                    }}
                                  >
                                    {deepAnalytics.flow_impact.badge}
                                  </span>
                                </div>
                                <div className="impact-score-display">
                                  <span className="impact-score-num">{deepAnalytics.flow_impact.score}</span>
                                  <span className="impact-score-denom">/ 100 Impact Score</span>
                                </div>
                              </div>
                              
                              <div className="impact-metrics-strip">
                                <div className="impact-metric-box">
                                  <span className="imb-label">Share-Eq Notional Flow</span>
                                  <span className="imb-val font-mono">
                                    ${formatKMB(deepAnalytics.flow_impact.notional_flow)}
                                    {deepAnalytics.flow_impact.est_premium_flow != null && (
                                      <span style={{ display: 'block', fontSize: '0.68rem', color: '#94a3b8', fontWeight: 500 }}>
                                        Est. Cash Prem: ~${formatKMB(deepAnalytics.flow_impact.est_premium_flow)}
                                      </span>
                                    )}
                                  </span>
                                </div>
                                <div className="impact-metric-box">
                                  <span className="imb-label">Net Directional Delta Flow</span>
                                  <span className="imb-val font-mono" style={{ color: (deepAnalytics.flow_impact.net_delta_flow || 0) >= 0 ? '#10b981' : '#f87171' }}>
                                    {formatSignedCompact(deepAnalytics.flow_impact.net_delta_flow || 0, true)}
                                  </span>
                                </div>
                                <div className="impact-metric-box">
                                  <span className="imb-label">Order Flow Imbalance</span>
                                  <span className="imb-val font-mono" style={{ color: (deepAnalytics.flow_impact.call_vol_pct || 50) >= 50 ? '#10b981' : '#f87171' }}>
                                    {deepAnalytics.flow_impact.imbalance_ratio}x {deepAnalytics.flow_impact.call_vol_pct >= 50 ? 'Calls' : 'Puts'} ({Math.round(deepAnalytics.flow_impact.call_vol_pct || 50)}% C)
                                  </span>
                                </div>
                                <div className="impact-metric-box">
                                  <span className="imb-label">Flow Driver Vector</span>
                                  <span 
                                    className="imb-val highlight-small"
                                    title={deepAnalytics.flow_impact.driver_label}
                                    style={{
                                      color: deepAnalytics.flow_impact.driver_label?.includes('⚠️') ? '#fbbf24' :
                                             deepAnalytics.flow_impact.driver_label?.includes('🚀') ? '#10b981' :
                                             deepAnalytics.flow_impact.driver_label?.includes('🛡️') ? '#38bdf8' :
                                             deepAnalytics.flow_impact.driver_label?.includes('🌪️') ? '#f43f5e' : '#38bdf8'
                                    }}
                                  >
                                    {deepAnalytics.flow_impact.driver_label}
                                  </span>
                                </div>
                              </div>

                              <div 
                                className="impact-implication-note"
                                style={{
                                  borderColor: deepAnalytics.flow_impact.driver_label?.includes('⚠️') ? '#fbbf24' :
                                               deepAnalytics.flow_impact.driver_label?.includes('🌪️') ? '#f43f5e' :
                                               deepAnalytics.flow_impact.driver_label?.includes('🚀') ? '#10b981' : '#f59e0b',
                                  background: deepAnalytics.flow_impact.driver_label?.includes('⚠️') ? 'rgba(251, 191, 36, 0.08)' :
                                              deepAnalytics.flow_impact.driver_label?.includes('🌪️') ? 'rgba(244, 63, 94, 0.08)' :
                                              deepAnalytics.flow_impact.driver_label?.includes('🚀') ? 'rgba(16, 185, 129, 0.08)' : 'rgba(245, 158, 11, 0.08)'
                                }}
                              >
                                <strong style={{
                                  color: deepAnalytics.flow_impact.driver_label?.includes('⚠️') ? '#fbbf24' :
                                         deepAnalytics.flow_impact.driver_label?.includes('🌪️') ? '#f43f5e' :
                                         deepAnalytics.flow_impact.driver_label?.includes('🚀') ? '#10b981' : '#fbbf24'
                                }}>
                                  Market Maker Microstructure Implication:&nbsp;
                                </strong>
                                <span>{deepAnalytics.flow_impact.implication}</span>
                              </div>
                            </div>
                          )}

                          <div className="ai-rationale-section">
                            <div className="rationale-header">
                              <Compass size={16} color="#38bdf8" />
                              <span>Dealer Microstructure &amp; Institutional Order Flow Rationale</span>
                            </div>
                            <p className="rationale-body">
                              {ai.microstructure_rationale}
                            </p>
                          </div>

                          {ai.execution_checklist?.length > 0 && (
                            <div className="execution-checklist-wrap">
                              <div className="checklist-title">
                                <Target size={16} color="#10b981" />
                                <span>Institutional Trade Execution Checklist</span>
                              </div>
                              <div className="checklist-steps">
                                {ai.execution_checklist.map((step, idx) => (
                                  <div key={idx} className="checklist-step-item">
                                    <div className="step-num">{idx + 1}</div>
                                    <div className="step-content">
                                      <strong>{step.phase}</strong>
                                      <p>{step.detail}</p>
                                    </div>
                                  </div>
                                ))}
                              </div>
                            </div>
                          )}
                        </div>
                      </div>
                    );
                  })()}

                  {/* TAB 2: GREEK TREND BADGES & PARAMETERS MATRIX */}
                  {modalTab === 'greeks_matrix' && deepAnalytics && (() => {
                    const gm = deepAnalytics.greeks_matrix || {};
                    const ti = deepAnalytics.trend_indicators || {};
                    const gamma = gm.gamma || {};
                    const delta = gm.delta || {};
                    const vega = gm.vega_volatility || {};
                    const charm = gm.charm_theta || {};
                    const flow = gm.order_flow || {};
                    const risk = gm.risk_scores || {};
                    const netGexM = Number(gamma.net_gex_millions || 0);
                    const netDexM = Number(delta.net_dex_millions || 0);
                    const fallbackSpot = Number(deepAnalytics.spot_price || 0);
                    const fallbackZg = Number(gamma.zero_gamma || fallbackSpot);
                    const fallbackCw = Number(gamma.call_wall || fallbackSpot);
                    const fallbackPw = Number(gamma.put_wall || fallbackSpot);
                    const gexDexRegime = gm.gex_dex_regime || ti.gex_dex_regime || (() => {
                      const posG = netGexM >= 0;
                      const longD = netDexM >= 0;
                      const qId = posG ? (longD ? 'POS_GEX_LONG_DELTA' : 'POS_GEX_SHORT_DELTA') : (longD ? 'NEG_GEX_LONG_DELTA' : 'NEG_GEX_SHORT_DELTA');
                      return {
                        quadrant_id: qId,
                        badge: `${posG ? '+GEX' : '-GEX'} · ${longD ? 'LONG DELTA' : 'SHORT DELTA'}`,
                        headline: posG ? (longD ? 'Calm Bullish Pin / Buy-the-Dip Grind' : 'Capped / Hesitant Mean-Reversion') : (longD ? 'Volatile Squeeze / Whippy Upside' : 'Bearish Accelerator / Cascade Trap'),
                        color: posG ? (longD ? '#10b981' : '#fbbf24') : (longD ? '#38bdf8' : '#f43f5e'),
                        spot_vs_zero_gamma: fallbackSpot >= fallbackZg ? 'ABOVE' : 'BELOW',
                        why_coexist: posG && !longD
                          ? `ATM/short-DTE calls dominate Gamma (+GEX $${netGexM.toFixed(2)}M) while deeper ITM/longer-DTE put delta or dealer long-put flow keeps Net DEX negative (-$${Math.abs(netDexM).toFixed(2)}M).`
                          : `Net GEX (${netGexM >= 0 ? '+' : '-'}$${Math.abs(netGexM).toFixed(2)}M) paired with Net DEX (${netDexM >= 0 ? '+' : '-'}$${Math.abs(netDexM).toFixed(2)}M).`,
                        tape_behavior: posG && !longD
                          ? `Dips are cushioned ${fallbackSpot >= fallbackZg ? 'above' : 'near'} Zero Gamma ($${fallbackZg.toFixed(2)}), while rallies face overhead supply toward Call Wall ($${fallbackCw.toFixed(2)}) until puts bleed off.`
                          : `Spot sits ${fallbackSpot >= fallbackZg ? 'above' : 'below'} Zero Gamma ($${fallbackZg.toFixed(2)}) between Put Wall ($${fallbackPw.toFixed(2)}) and Call Wall ($${fallbackCw.toFixed(2)}).`,
                        bull_trigger: `Hold >= Zero Gamma ($${fallbackZg.toFixed(2)}) as IV cools/charm decays → dealers unwind short hedges toward $${fallbackCw.toFixed(2)}.`,
                        bear_trigger: `Break below Zero Gamma ($${fallbackZg.toFixed(2)}) flips +GEX support into dealer selling toward $${fallbackPw.toFixed(2)}.`,
                      };
                    })();
                    const quadDefs = [
                      { id: 'POS_GEX_LONG_DELTA', label: '+GEX · Long Δ', note: 'Calm bull pin / dip-buy grind', color: '#10b981' },
                      { id: 'POS_GEX_SHORT_DELTA', label: '+GEX · Short Δ', note: 'Cushioned dips, heavy rallies (put unwind)', color: '#fbbf24' },
                      { id: 'NEG_GEX_LONG_DELTA', label: '-GEX · Long Δ', note: 'Whippy two-sided upside squeeze', color: '#38bdf8' },
                      { id: 'NEG_GEX_SHORT_DELTA', label: '-GEX · Short Δ', note: 'Negative-gamma downside cascade risk', color: '#f43f5e' },
                    ];
                    const vanna = deepAnalytics.vanna_analysis || gm.vanna_analysis || null;
                    const vannaVp = vanna?.vanna_pillars || {};

                    return (
                      <div className="greeks-tab-content">
                        <div className="greeks-summary-bar">
                          <div className="sum-item">
                            <span className="lbl">Spot Price</span>
                            <span className="val">${deepAnalytics.spot_price?.toFixed(2)}</span>
                          </div>
                          <div className="sum-item">
                            <span className="lbl">Call Wall (Resistance)</span>
                            <span className="val" style={{ color: '#10b981' }}>${gamma.call_wall}</span>
                          </div>
                          <div className="sum-item">
                            <span className="lbl">Put Wall (Floor)</span>
                            <span className="val" style={{ color: '#f87171' }}>${gamma.put_wall}</span>
                          </div>
                          <div className="sum-item">
                            <span className="lbl">Zero Gamma Flip</span>
                            <span className="val" style={{ color: '#c084fc' }}>${gamma.zero_gamma}</span>
                          </div>
                          <div className="sum-item">
                            <span className="lbl">Max Pain Strike</span>
                            <span className="val" style={{ color: '#fbbf24' }}>${charm.max_pain}</span>
                          </div>
                          <div className="sum-item">
                            <span className="lbl">1-Day Expected Move</span>
                            <span className="val font-mono">&plusmn;${vega.expected_move_1d} ({vega.expected_move_1d_pct}%)</span>
                          </div>
                        </div>

                        {/* GEX x DEX REGIME SYNTHESIS BANNER */}
                        <div
                          className="gex-dex-synthesis-banner"
                          data-testid="gex-dex-regime-banner"
                          style={{ borderLeft: `4px solid ${gexDexRegime.color || '#38bdf8'}` }}
                        >
                          <div className="gex-dex-header">
                            <div className="gex-dex-title-wrap">
                              <span
                                className="trend-pill"
                                style={{
                                  background: `${gexDexRegime.color || '#38bdf8'}22`,
                                  color: gexDexRegime.color || '#38bdf8',
                                  border: `1px solid ${gexDexRegime.color || '#38bdf8'}55`,
                                }}
                              >
                                {gexDexRegime.badge}
                              </span>
                              <span className="gex-dex-headline">
                                {gexDexRegime.headline}
                              </span>
                            </div>
                            <span
                              className="gex-dex-zg-chip"
                              style={{
                                color: gexDexRegime.spot_vs_zero_gamma === 'ABOVE' ? '#34d399' : '#fda4af',
                                borderColor: gexDexRegime.spot_vs_zero_gamma === 'ABOVE' ? 'rgba(16, 185, 129, 0.4)' : 'rgba(244, 63, 94, 0.4)',
                                background: gexDexRegime.spot_vs_zero_gamma === 'ABOVE' ? 'rgba(16, 185, 129, 0.12)' : 'rgba(244, 63, 94, 0.12)',
                              }}
                            >
                              Spot ${deepAnalytics.spot_price?.toFixed(2)} {gexDexRegime.spot_vs_zero_gamma} Zero γ ${gamma.zero_gamma}
                            </span>
                          </div>

                          <div className="gex-dex-body">
                            <div><strong>Why Both Coexist:</strong> {gexDexRegime.why_coexist}</div>
                            <div><strong>Tape Behavior:</strong> {gexDexRegime.tape_behavior}</div>
                          </div>

                          <div className="gex-dex-triggers-grid">
                            <div className="gex-dex-trigger bull">
                              <span className="trig-lbl">🟢 Upside / Unwind Trigger</span>
                              <span className="trig-txt">{gexDexRegime.bull_trigger}</span>
                            </div>
                            <div className="gex-dex-trigger bear">
                              <span className="trig-lbl">🔴 Downside / Flip Trigger</span>
                              <span className="trig-txt">{gexDexRegime.bear_trigger}</span>
                            </div>
                          </div>

                          <div className="gex-dex-quadrant-strip">
                            {quadDefs.map((q) => {
                              const isAct = gexDexRegime.quadrant_id === q.id;
                              return (
                                <div
                                  key={q.id}
                                  className={`gex-dex-quad-chip ${isAct ? 'active' : ''}`}
                                  style={isAct ? { borderColor: q.color, background: `${q.color}1a` } : undefined}
                                >
                                  <span className="quad-name" style={{ color: isAct ? q.color : '#cbd5e1' }}>
                                    {isAct ? '● ' : ''}{q.label}
                                  </span>
                                  <span className="quad-note">{q.note}</span>
                                </div>
                              );
                            })}
                          </div>
                        </div>

                        <div className="trend-cards-grid">
                          {/* 1. GAMMA EXPOSURE */}
                          <div className="trend-card" style={{ borderLeft: `4px solid ${ti.gamma?.color || '#38bdf8'}` }}>
                            <div className="card-top">
                              <span className="card-title">Gamma Exposure (GEX)</span>
                              <span className="trend-pill" style={{ background: `${ti.gamma?.color}20`, color: ti.gamma?.color, border: `1px solid ${ti.gamma?.color}50` }}>
                                {ti.gamma?.badge}
                              </span>
                            </div>
                            <div className="card-metric-row">
                              <span className="primary-metric" style={{ color: (gamma.net_gex_millions || 0) >= 0 ? '#10b981' : '#f87171' }}>
                                {formatSignedDollar(gamma.net_gex_millions, 'M', 2, true)}
                              </span>
                              <span className="metric-context">Net Gamma / pt</span>
                            </div>
                            <p className="card-desc">{ti.gamma?.desc}</p>
                            <div className="card-footer-stats">
                              <span>Call GEX: <strong style={{ color: '#10b981' }}>+${Math.abs(gamma.call_gex_millions || 0).toFixed(2)}M</strong></span>
                              <span>Put GEX: <strong style={{ color: '#f87171' }}>-${Math.abs(gamma.put_gex_millions || 0).toFixed(2)}M</strong></span>
                            </div>
                          </div>

                          {/* 2. DELTA FLOW */}
                          <div className="trend-card" style={{ borderLeft: `4px solid ${(delta.net_dex_millions || 0) >= 0 ? '#10b981' : '#f87171'}` }}>
                            <div className="card-top">
                              <span className="card-title">Dealer Net Delta (DEX)</span>
                              <span className="trend-pill" style={{ 
                                background: (delta.net_dex_millions || 0) >= 0 ? 'rgba(16, 185, 129, 0.2)' : 'rgba(239, 68, 68, 0.2)', 
                                color: (delta.net_dex_millions || 0) >= 0 ? '#10b981' : '#f87171' 
                              }}>
                                {(delta.net_dex_millions || 0) >= 0 ? '↑ LONG DELTA' : '↓ SHORT DELTA'}
                              </span>
                            </div>
                            <div className="card-metric-row">
                              <span className="primary-metric" style={{ color: (delta.net_dex_millions || 0) >= 0 ? '#10b981' : '#f87171' }}>
                                {formatSignedDollar(delta.net_dex_millions, 'M', 2, true)}
                              </span>
                              <span className="metric-context">Aggregate Delta</span>
                            </div>
                            <p className="card-desc">
                              {netGexM >= 0 && netDexM < 0
                                ? `+GEX + Short Delta Pairing: Near-ATM/short-DTE call gamma drives +GEX (+$${netGexM.toFixed(2)}M), while ITM/longer-DTE put delta (or dealer long-put flow) keeps aggregate Net DEX negative (-$${Math.abs(netDexM).toFixed(2)}M) around $${delta.absolute_delta_strike}—dips stay cushioned, rallies feel heavy until puts unwind.`
                                : `Absolute delta gravity is concentrated at the $${delta.absolute_delta_strike} strike. Aggregate Net DEX is ${netDexM >= 0 ? 'positive (long delta)' : 'negative (short delta)'} across listed option open interest.`}
                            </p>
                            <div className="card-footer-stats">
                              <span>Abs Delta Strike: <strong>${delta.absolute_delta_strike}</strong></span>
                              <span>PCR Vol: <strong>{flow.pcr_vol}</strong></span>
                            </div>
                          </div>

                          {/* 3. IMPLIED VOLATILITY, CLEAN VRP & EVENT KINK */}
                          <div className="trend-card" style={{ borderLeft: `4px solid ${vega.event_vol_color || ti.iv?.color || '#a855f7'}` }}>
                            <div className="card-top">
                              <span className="card-title">30D ATM IV, 52W IVR/IVP &amp; Clean VRP</span>
                              <div style={{ display: 'flex', alignItems: 'center', gap: '5px', flexWrap: 'wrap' }}>
                                {vega.iv_live_source === 'TRADIER_ORATS_SMV' && (
                                  <span
                                    data-testid="modal-orats-smv-badge"
                                    style={{
                                      fontSize: '0.6rem',
                                      fontWeight: 800,
                                      padding: '1px 5px',
                                      borderRadius: '4px',
                                      background: 'rgba(16, 185, 129, 0.16)',
                                      color: '#34d399',
                                      border: '1px solid rgba(16, 185, 129, 0.45)',
                                    }}
                                    title="Live 30D ATM IV sourced from Tradier ORATS Smoothed Market Vol (smv_vol)"
                                  >
                                    ORATS SMV
                                  </span>
                                )}
                                <span className="trend-pill" style={{ background: `${vega.vrp_color || ti.iv?.color}20`, color: vega.vrp_color || ti.iv?.color, border: `1px solid ${vega.vrp_color || ti.iv?.color}50` }}>
                                  {vega.event_kink_detected ? vega.event_vol_badge : (vega.clean_vrp_spread != null ? `cVRP ${vega.clean_vrp_spread >= 0 ? '+' : ''}${vega.clean_vrp_spread}%` : `${ti.iv?.arrow} ${ti.iv?.badge}`)}
                                </span>
                              </div>
                            </div>
                            <div className="card-metric-row">
                              <span className="primary-metric" style={{ color: '#38bdf8' }}>
                                {vega.atm_iv_pct}%
                              </span>
                              <span className="metric-context">
                                Clean: <strong style={{ color: '#e2e8f0' }}>{vega.clean_iv_pct ?? vega.atm_iv_pct}%</strong> · HV20: <strong style={{ color: '#e2e8f0' }}>{vega.hv_20d ?? '—'}%</strong> · 5D: <strong style={{ color: ti.iv?.color }}>{ti.iv?.value}</strong>
                              </span>
                            </div>
                            <p className="card-desc">{vega.vrp_label || ti.iv?.desc}</p>
                            <div className="card-footer-stats" style={{ flexWrap: 'wrap', gap: '8px' }}>
                              <span>52W IVR: <strong>{vega.iv_rank_52w ?? vega.iv_rank_30d}%</strong></span>
                              <span>52W IVP: <strong>{vega.iv_percentile_52w ?? vega.iv_percentile_30d}%</strong></span>
                              <span>{vega.iv_history_days || 30}D IVR: <strong>{vega.iv_rank_30d}%</strong></span>
                              {vega.iv_52w_low != null && vega.iv_52w_high != null && (
                                <span>52W Range: <strong>{vega.iv_52w_low}–{vega.iv_52w_high}%</strong></span>
                              )}
                            </div>
                          </div>

                          {/* 4. 25-DELTA CRASH SKEW */}
                          <div className="trend-card" style={{ borderLeft: `4px solid ${ti.skew?.color || '#f43f5e'}` }}>
                            <div className="card-top">
                              <span className="card-title">25-Delta Put/Call Skew</span>
                              <span className="trend-pill" style={{ background: `${ti.skew?.color}20`, color: ti.skew?.color, border: `1px solid ${ti.skew?.color}50` }}>
                                {ti.skew?.arrow} {ti.skew?.badge}
                              </span>
                            </div>
                            <div className="card-metric-row">
                              <span className="primary-metric" style={{ color: vega.skew_25d > 0 ? '#f87171' : '#38bdf8' }}>
                                {vega.skew_25d > 0 ? '+' : ''}{vega.skew_25d}%
                              </span>
                              <span className="metric-context">30D Skew Rank: <strong>{vega.skew_rank_30d}%</strong></span>
                            </div>
                            <p className="card-desc">{ti.skew?.desc}</p>
                            <div className="card-footer-stats">
                              <span>Downside Bias: <strong>{vega.skew_25d > 0 ? 'Puts Over Calls' : 'Calls Over Puts'}</strong></span>
                              <span>Protection Cost: <strong>{vega.skew_rank_30d > 70 ? 'Expensive' : 'Cheap'}</strong></span>
                            </div>
                          </div>

                          {/* 5. MULTI-SESSION OI ACCUMULATION */}
                          <div className="trend-card" style={{ borderLeft: `4px solid ${ti.oi?.color || '#10b981'}` }}>
                            <div className="card-top">
                              <span className="card-title">5-Day Open Interest Flow</span>
                              <span className="trend-pill" style={{ background: `${ti.oi?.color}20`, color: ti.oi?.color, border: `1px solid ${ti.oi?.color}50` }}>
                                {ti.oi?.arrow} {ti.oi?.badge}
                              </span>
                            </div>
                            <div className="card-metric-row">
                              <span className="primary-metric" style={{ color: ti.oi?.color }}>
                                {ti.oi?.value}
                              </span>
                              <span className="metric-context">Total OI: {flow.total_oi?.toLocaleString()}</span>
                            </div>
                            <p className="card-desc">{ti.oi?.desc}</p>
                            <div className="card-footer-stats">
                              <span>Call OI: <strong style={{ color: '#10b981' }}>{flow.call_oi?.toLocaleString()}</strong></span>
                              <span>Put OI: <strong style={{ color: '#f87171' }}>{flow.put_oi?.toLocaleString()}</strong></span>
                            </div>
                          </div>

                          {/* 6. VOLUME PACE & GAUGE RISK */}
                          <div className="trend-card" style={{ borderLeft: `4px solid ${ti.volume?.color || '#f59e0b'}` }}>
                            <div className="card-top">
                              <span className="card-title">Unusual Volume &amp; Fragility Risk</span>
                              <span className="trend-pill" style={{ background: `${ti.volume?.color}20`, color: ti.volume?.color, border: `1px solid ${ti.volume?.color}50` }}>
                                {ti.volume?.badge}
                              </span>
                            </div>
                            <div className="card-metric-row">
                              <span className="primary-metric" style={{ color: '#f59e0b' }}>
                                {flow.vol_ratio_20d}x
                              </span>
                              <span className="metric-context">Relative to 20D Baseline</span>
                            </div>
                            <p className="card-desc">{ti.volume?.desc}</p>
                            <div className="card-footer-stats">
                              <span>Squeeze: <strong style={{ color: ti.squeeze_risk?.color }}>{risk.squeeze_score}/100</strong></span>
                              <span>Cascade: <strong style={{ color: ti.cascade_risk?.color }}>{risk.cascade_score}/100</strong></span>
                              <span>Pin: <strong style={{ color: ti.pin_risk?.color }}>{risk.pin_score}/100</strong></span>
                            </div>
                          </div>

                          {/* 7. VANNA RALLY & TAILWIND ATTRIBUTION */}
                          {vanna && (
                            <div
                              className="trend-card trend-card-wide"
                              data-testid="greeks-vanna-card"
                              style={{ borderLeft: `4px solid ${vanna.vanna_rally_color || '#10b981'}` }}
                            >
                              <div className="card-top">
                                <span className="card-title">🔥 Vanna Rally &amp; Tailwind Attribution</span>
                                <div style={{ display: 'flex', alignItems: 'center', gap: '8px', flexWrap: 'wrap' }}>
                                  {vanna.net_vex_millions != null && (
                                    <span className="metric-context" style={{ fontFamily: 'monospace' }}>
                                      Net Vanna (VEX): <strong style={{ color: '#e2e8f0' }}>{formatSignedDollar(vanna.net_vex_millions, 'M', 2, true)}</strong>
                                    </span>
                                  )}
                                  <span
                                    className="trend-pill"
                                    style={{
                                      background: `${vanna.vanna_rally_color || '#10b981'}22`,
                                      color: vanna.vanna_rally_color || '#10b981',
                                      border: `1px solid ${vanna.vanna_rally_color || '#10b981'}55`,
                                    }}
                                  >
                                    {vanna.vanna_rally_badge}
                                  </span>
                                </div>
                              </div>

                              <div className="card-metric-row">
                                <span className="primary-metric" style={{ color: vanna.vanna_rally_color || '#10b981' }}>
                                  Fuel {vanna.vanna_fuel_pct}% <span style={{ fontSize: '0.88rem', color: '#94a3b8' }}>· Score {vanna.vanna_rally_score}%</span>
                                </span>
                                <span className="metric-context">
                                  5D Ret: <strong style={{ color: (vanna.ret_5d || 0) >= 0 ? '#10b981' : '#f87171' }}>{(vanna.ret_5d || 0) >= 0 ? '+' : ''}{vanna.ret_5d ?? 0}%</strong>
                                  {' · '}5D Put OI: <strong>{(vanna.put_oi_chg_5d_pct || 0) >= 0 ? '+' : ''}{vanna.put_oi_chg_5d_pct ?? 0}%</strong>
                                  {' · '}Call Flow: <strong>{vanna.call_vol_pct ?? 50}%</strong>
                                </span>
                              </div>

                              <div className="vanna-pillars-strip">
                                <div className="vanna-pillar-chip">
                                  <span>25Δ Put Skew (35%)</span>
                                  <strong>{vannaVp.skew_fuel ?? '—'}/100</strong>
                                </div>
                                <div className="vanna-pillar-chip">
                                  <span>Clean IV / VRP (30%)</span>
                                  <strong>{vannaVp.iv_vrp_fuel ?? '—'}/100</strong>
                                </div>
                                <div className="vanna-pillar-chip">
                                  <span>Dealer GEX (20%)</span>
                                  <strong>{vannaVp.gex_fuel ?? '—'}/100</strong>
                                </div>
                                <div className="vanna-pillar-chip">
                                  <span>Put OI Retention (15%)</span>
                                  <strong>{vannaVp.put_oi_fuel ?? '—'}/100</strong>
                                </div>
                                {(vannaVp.stress_penalty || 0) > 0 && (
                                  <div className="vanna-pillar-chip stress">
                                    <span>Event / Stress Penalty</span>
                                    <strong>-{vannaVp.stress_penalty}</strong>
                                  </div>
                                )}
                              </div>

                              {vanna.vanna_mechanism && (
                                <p className="card-desc" style={{ color: '#cbd5e1' }}>
                                  <strong>Dealer Flow Mechanism:</strong> {vanna.vanna_mechanism}
                                </p>
                              )}

                              {Array.isArray(vanna.vanna_reasons) && vanna.vanna_reasons.length > 0 && (
                                <ul className="vanna-reasons-list" data-testid="greeks-vanna-reasons">
                                  {vanna.vanna_reasons.map((rsn, idx) => (
                                    <li key={idx}>{rsn}</li>
                                  ))}
                                </ul>
                              )}
                            </div>
                          )}
                        </div>
                      </div>
                    );
                  })()}

                  {/* TAB 3: 30-DAY MULTI-PARAMETER TREND CHARTS */}
                  {modalTab === 'trends_30d' && deepAnalytics && (() => {
                    const history = deepAnalytics.history || [];
                    if (!history.length) {
                      return <div style={{ padding: '3rem', textAlign: 'center', color: '#94a3b8' }}>No 30-day historical time-series available for {deepAnalytics.ticker}.</div>;
                    }

                    const N = history.length;
                    const activeIdx = hoveredHistoryIndex !== null ? hoveredHistoryIndex : N - 1;
                    const activeH = history[activeIdx] || history[N - 1];
                    const isLatest = activeIdx === N - 1;

                    // Common chart dimensions
                    const svgW = 760;
                    const svgH = 190;
                    const padLeft = 65;
                    const padRight = 55;
                    const padTop = 18;
                    const padBottom = 32;
                    const plotW = svgW - padLeft - padRight;
                    const plotH = svgH - padTop - padBottom;
                    const xPos = (i) => padLeft + (i / Math.max(N - 1, 1)) * plotW;

                    // HUD calculations
                    const painDiff = activeH.spot_price - activeH.max_pain;
                    const painDiffPct = activeH.max_pain > 0 ? (painDiff / activeH.max_pain) * 100 : 0;
                    const callOIPct = activeH.total_oi > 0 ? (activeH.call_oi / activeH.total_oi) * 100 : 50;
                    const putOIPct = 100 - callOIPct;
                    const callVolPct = activeH.call_vol_pct || (activeH.total_vol > 0 ? (activeH.call_vol / activeH.total_vol) * 100 : 50);

                    // Reusable mouse-tracking overlay
                    const renderHoverOverlay = () => (
                      <>
                        {hoveredHistoryIndex !== null && (
                          <line
                            x1={xPos(hoveredHistoryIndex)}
                            x2={xPos(hoveredHistoryIndex)}
                            y1={padTop}
                            y2={padTop + plotH}
                            stroke="rgba(255, 255, 255, 0.45)"
                            strokeWidth="1.5"
                            strokeDasharray="3 3"
                            pointerEvents="none"
                          />
                        )}
                        {history.map((h, i) => {
                          const colW = plotW / N;
                          const colX = padLeft + i * colW;
                          return (
                            <rect
                              key={i}
                              x={colX}
                              y={padTop}
                              width={colW}
                              height={plotH}
                              fill="transparent"
                              style={{ cursor: 'crosshair' }}
                              onMouseEnter={() => setHoveredHistoryIndex(i)}
                            />
                          );
                        })}
                      </>
                    );

                    // Reusable X-Axis dates
                    const renderXAxis = () => (
                      <g className="x-axis-group">
                        {[0, Math.floor(N * 0.25), Math.floor(N * 0.5), Math.floor(N * 0.75), N - 1].map((idx) => {
                          if (!history[idx]) return null;
                          return (
                            <text
                              key={idx}
                              x={xPos(idx)}
                              y={padTop + plotH + 20}
                              fill="#94a3b8"
                              fontSize="10"
                              fontFamily="monospace"
                              textAnchor="middle"
                            >
                              {history[idx].date.slice(5)}
                            </text>
                          );
                        })}
                      </g>
                    );

                    // 1. CHART: Spot Price vs Max Pain
                    const renderPriceMaxPainChart = () => {
                      const prices = history.map(h => h.spot_price);
                      const pains = history.map(h => h.max_pain);
                      const minP = Math.floor(Math.min(...prices, ...pains) * 0.98);
                      const maxP = Math.ceil(Math.max(...prices, ...pains) * 1.02);
                      const rangeP = maxP - minP || 1;
                      const yP = (val) => padTop + plotH - ((val - minP) / rangeP) * plotH;

                      const pricePoints = history.map((h, i) => `${xPos(i).toFixed(1)},${yP(h.spot_price).toFixed(1)}`).join(' ');
                      const painPoints = history.map((h, i) => `${xPos(i).toFixed(1)},${yP(h.max_pain).toFixed(1)}`).join(' ');
                      const areaPoints = `${xPos(0).toFixed(1)},${(padTop + plotH).toFixed(1)} ${pricePoints} ${xPos(N - 1).toFixed(1)},${(padTop + plotH).toFixed(1)}`;

                      return (
                        <div className="svg-chart-card">
                          <div className="svg-chart-title-bar">
                            <span className="chart-title-text">
                              💵 Spot Price vs Options Max Pain Trend Curves ($)
                            </span>
                            <div className="chart-legend-items">
                              <span style={{ color: '#38bdf8' }}>— Spot Price: ${activeH.spot_price.toFixed(2)}</span>
                              <span style={{ color: '#fbbf24' }}>-- Max Pain: ${activeH.max_pain.toFixed(2)}</span>
                            </div>
                          </div>
                          <div className="interactive-svg-container" onMouseLeave={() => setHoveredHistoryIndex(null)}>
                            <svg viewBox={`0 0 ${svgW} ${svgH}`} style={{ width: '100%', height: 'auto', display: 'block' }}>
                              <defs>
                                <linearGradient id="spotAreaGrad" x1="0" y1="0" x2="0" y2="1">
                                  <stop offset="0%" stopColor="#38bdf8" stopOpacity="0.28" />
                                  <stop offset="100%" stopColor="#38bdf8" stopOpacity="0.0" />
                                </linearGradient>
                              </defs>
                              {/* Grid lines & Y-ticks */}
                              {[0, 0.33, 0.66, 1].map((ratio, idx) => {
                                const y = padTop + plotH * (1 - ratio);
                                const val = minP + rangeP * ratio;
                                return (
                                  <g key={idx}>
                                    <line x1={padLeft} x2={padLeft + plotW} y1={y} y2={y} stroke="rgba(255,255,255,0.06)" strokeDasharray="3 3" />
                                    <text x={padLeft - 8} y={y + 3.5} fill="#64748b" fontSize="10" fontFamily="monospace" textAnchor="end">
                                      ${val.toFixed(1)}
                                    </text>
                                  </g>
                                );
                              })}
                              {/* Area fill */}
                              <polygon points={areaPoints} fill="url(#spotAreaGrad)" />
                              {/* Max Pain Line */}
                              <polyline points={painPoints} fill="none" stroke="#fbbf24" strokeWidth="1.8" strokeDasharray="4 3" />
                              {/* Spot Price Line */}
                              <polyline points={pricePoints} fill="none" stroke="#38bdf8" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" />
                              {/* Session Anchor Dots */}
                              {history.map((h, i) => (
                                <g key={i}>
                                  <circle cx={xPos(i)} cy={yP(h.spot_price)} r={activeIdx === i ? 4.5 : 1.8} fill="#38bdf8" opacity={activeIdx === i ? 1 : 0.4} />
                                  <circle cx={xPos(i)} cy={yP(h.max_pain)} r={activeIdx === i ? 3.5 : 1.5} fill="#fbbf24" opacity={activeIdx === i ? 1 : 0.4} />
                                </g>
                              ))}
                              {/* Active dots */}
                              <circle cx={xPos(activeIdx)} cy={yP(activeH.spot_price)} r="4.5" fill="#38bdf8" stroke="#ffffff" strokeWidth="1.8" />
                              <circle cx={xPos(activeIdx)} cy={yP(activeH.max_pain)} r="3.5" fill="#fbbf24" stroke="#ffffff" strokeWidth="1.5" />
                              {renderXAxis()}
                              {renderHoverOverlay()}
                            </svg>
                          </div>
                        </div>
                      );
                    };

                    // 2. CHART: Call OI vs Put OI & PCR (Continuous Trend Curves)
                    const renderOIChart = () => {
                      const allOIs = history.flatMap(h => [h.call_oi, h.put_oi]).filter(v => typeof v === 'number' && v > 0);
                      const rawMinOI = allOIs.length ? Math.min(...allOIs) : 0;
                      const rawMaxOI = allOIs.length ? Math.max(...allOIs) : 1;
                      const oiDelta = rawMaxOI - rawMinOI || 1;
                      // Dynamic adaptive padding so curves clearly sweep vertically across the chart canvas
                      const minOI = Math.max(0, Math.floor(rawMinOI - oiDelta * 0.12));
                      const maxOI = Math.ceil(rawMaxOI + oiDelta * 0.12);
                      const rangeOI = maxOI - minOI || 1;
                      const yOI = (val) => padTop + plotH - ((val - minOI) / rangeOI) * plotH;

                      const pcrs = history.map(h => h.pcr_oi || 1.0);
                      const rawMinPCR = Math.min(...pcrs);
                      const rawMaxPCR = Math.max(...pcrs);
                      const pcrDelta = rawMaxPCR - rawMinPCR || 0.05;
                      const pcrPad = Math.max(pcrDelta * 0.20, 0.02);
                      const minPCR = Math.max(0, Number((rawMinPCR - pcrPad).toFixed(2)));
                      const maxPCR = Number((rawMaxPCR + pcrPad).toFixed(2));
                      const rangePCR = maxPCR - minPCR || 1;
                      const yPCR = (val) => padTop + plotH - ((val - minPCR) / rangePCR) * plotH;

                      const callOIPoints = history.map((h, i) => `${xPos(i).toFixed(1)},${yOI(h.call_oi).toFixed(1)}`).join(' ');
                      const putOIPoints = history.map((h, i) => `${xPos(i).toFixed(1)},${yOI(h.put_oi).toFixed(1)}`).join(' ');
                      const pcrPoints = history.map((h, i) => `${xPos(i).toFixed(1)},${yPCR(h.pcr_oi).toFixed(1)}`).join(' ');

                      const callAreaPoints = `${xPos(0).toFixed(1)},${(padTop + plotH).toFixed(1)} ${callOIPoints} ${xPos(N - 1).toFixed(1)},${(padTop + plotH).toFixed(1)}`;
                      const putAreaPoints = `${xPos(0).toFixed(1)},${(padTop + plotH).toFixed(1)} ${putOIPoints} ${xPos(N - 1).toFixed(1)},${(padTop + plotH).toFixed(1)}`;

                      return (
                        <div className="svg-chart-card">
                          <div className="svg-chart-title-bar">
                            <span className="chart-title-text">
                              ⚖️ Open Interest Dynamics: Call OI vs Put OI & PCR Curves
                            </span>
                            <div className="chart-legend-items">
                              <span style={{ color: '#10b981' }}>— Call OI: {formatKMB(activeH.call_oi)}</span>
                              <span style={{ color: '#ef4444' }}>— Put OI: {formatKMB(activeH.put_oi)}</span>
                              <span style={{ color: '#f59e0b' }}>-- PCR OI: {activeH.pcr_oi?.toFixed(2)}</span>
                            </div>
                          </div>
                          <div className="interactive-svg-container" onMouseLeave={() => setHoveredHistoryIndex(null)}>
                            <svg viewBox={`0 0 ${svgW} ${svgH}`} style={{ width: '100%', height: 'auto', display: 'block' }}>
                              <defs>
                                <linearGradient id="callOIAreaGrad" x1="0" y1="0" x2="0" y2="1">
                                  <stop offset="0%" stopColor="#10b981" stopOpacity="0.22" />
                                  <stop offset="100%" stopColor="#10b981" stopOpacity="0.0" />
                                </linearGradient>
                                <linearGradient id="putOIAreaGrad" x1="0" y1="0" x2="0" y2="1">
                                  <stop offset="0%" stopColor="#ef4444" stopOpacity="0.18" />
                                  <stop offset="100%" stopColor="#ef4444" stopOpacity="0.0" />
                                </linearGradient>
                              </defs>
                              {/* Grid lines & Dual Ticks */}
                              {[0, 0.33, 0.66, 1].map((ratio, idx) => {
                                const y = padTop + plotH * (1 - ratio);
                                const val = minOI + rangeOI * ratio;
                                const pcrVal = minPCR + rangePCR * ratio;
                                return (
                                  <g key={idx}>
                                    <line x1={padLeft} x2={padLeft + plotW} y1={y} y2={y} stroke="rgba(255,255,255,0.06)" strokeDasharray="3 3" />
                                    <text x={padLeft - 8} y={y + 3.5} fill="#64748b" fontSize="10" fontFamily="monospace" textAnchor="end">
                                      {formatKMB(val)}
                                    </text>
                                    <text x={padLeft + plotW + 8} y={y + 3.5} fill="#f59e0b" fontSize="9" fontFamily="monospace" textAnchor="start">
                                      {pcrVal.toFixed(2)}
                                    </text>
                                  </g>
                                );
                              })}
                              {/* Trend Area Fills */}
                              <polygon points={callAreaPoints} fill="url(#callOIAreaGrad)" />
                              <polygon points={putAreaPoints} fill="url(#putOIAreaGrad)" />
                              {/* Continuous Trend Curves */}
                              <polyline points={callOIPoints} fill="none" stroke="#10b981" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" />
                              <polyline points={putOIPoints} fill="none" stroke="#ef4444" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" />
                              <polyline points={pcrPoints} fill="none" stroke="#f59e0b" strokeWidth="1.8" strokeDasharray="3 3" />
                              {/* Session Anchor Dots */}
                              {history.map((h, i) => (
                                <g key={i}>
                                  <circle cx={xPos(i)} cy={yOI(h.call_oi)} r={activeIdx === i ? 4.5 : 1.8} fill="#10b981" opacity={activeIdx === i ? 1 : 0.4} />
                                  <circle cx={xPos(i)} cy={yOI(h.put_oi)} r={activeIdx === i ? 4.5 : 1.8} fill="#ef4444" opacity={activeIdx === i ? 1 : 0.4} />
                                </g>
                              ))}
                              {/* Active session indicators */}
                              <circle cx={xPos(activeIdx)} cy={yOI(activeH.call_oi)} r="4.5" fill="#10b981" stroke="#ffffff" strokeWidth="1.8" />
                              <circle cx={xPos(activeIdx)} cy={yOI(activeH.put_oi)} r="4.5" fill="#ef4444" stroke="#ffffff" strokeWidth="1.8" />
                              <circle cx={xPos(activeIdx)} cy={yPCR(activeH.pcr_oi)} r="3.5" fill="#f59e0b" stroke="#ffffff" strokeWidth="1.5" />
                              {renderXAxis()}
                              {renderHoverOverlay()}
                            </svg>
                          </div>
                        </div>
                      );
                    };

                    // 3. CHART: Call Volume vs Put Volume & PCR Vol (Continuous Trend Curves)
                    const renderVolumeChart = () => {
                      const allVols = history.flatMap(h => [h.call_vol, h.put_vol]).filter(v => typeof v === 'number' && v > 0);
                      const rawMinVol = allVols.length ? Math.min(...allVols) : 0;
                      const rawMaxVol = allVols.length ? Math.max(...allVols) : 1;
                      const volDelta = rawMaxVol - rawMinVol || 1;
                      const minVol = Math.max(0, Math.floor(rawMinVol - volDelta * 0.12));
                      const maxVol = Math.ceil(rawMaxVol + volDelta * 0.12);
                      const rangeVol = maxVol - minVol || 1;
                      const yVol = (val) => padTop + plotH - ((val - minVol) / rangeVol) * plotH;

                      const pcrs = history.map(h => h.pcr_vol || 1.0);
                      const rawMinPCR = Math.min(...pcrs);
                      const rawMaxPCR = Math.max(...pcrs);
                      const pcrDelta = rawMaxPCR - rawMinPCR || 0.05;
                      const pcrPad = Math.max(pcrDelta * 0.20, 0.02);
                      const minPCR = Math.max(0, Number((rawMinPCR - pcrPad).toFixed(2)));
                      const maxPCR = Number((rawMaxPCR + pcrPad).toFixed(2));
                      const rangePCR = maxPCR - minPCR || 1;
                      const yPCR = (val) => padTop + plotH - ((val - minPCR) / rangePCR) * plotH;

                      const callVolPoints = history.map((h, i) => `${xPos(i).toFixed(1)},${yVol(h.call_vol).toFixed(1)}`).join(' ');
                      const putVolPoints = history.map((h, i) => `${xPos(i).toFixed(1)},${yVol(h.put_vol).toFixed(1)}`).join(' ');
                      const pcrPoints = history.map((h, i) => `${xPos(i).toFixed(1)},${yPCR(h.pcr_vol).toFixed(1)}`).join(' ');

                      const callAreaPoints = `${xPos(0).toFixed(1)},${(padTop + plotH).toFixed(1)} ${callVolPoints} ${xPos(N - 1).toFixed(1)},${(padTop + plotH).toFixed(1)}`;
                      const putAreaPoints = `${xPos(0).toFixed(1)},${(padTop + plotH).toFixed(1)} ${putVolPoints} ${xPos(N - 1).toFixed(1)},${(padTop + plotH).toFixed(1)}`;

                      return (
                        <div className="svg-chart-card">
                          <div className="svg-chart-title-bar">
                            <span className="chart-title-text">
                              🌊 Daily Options Flow: Call Vol vs Put Vol & Volume PCR Curves
                            </span>
                            <div className="chart-legend-items">
                              <span style={{ color: '#10b981' }}>— Call Vol: {formatKMB(activeH.call_vol)}</span>
                              <span style={{ color: '#ef4444' }}>— Put Vol: {formatKMB(activeH.put_vol)}</span>
                              <span style={{ color: '#38bdf8' }}>-- PCR Vol: {activeH.pcr_vol?.toFixed(2)}</span>
                            </div>
                          </div>
                          <div className="interactive-svg-container" onMouseLeave={() => setHoveredHistoryIndex(null)}>
                            <svg viewBox={`0 0 ${svgW} ${svgH}`} style={{ width: '100%', height: 'auto', display: 'block' }}>
                              <defs>
                                <linearGradient id="callVolAreaGrad" x1="0" y1="0" x2="0" y2="1">
                                  <stop offset="0%" stopColor="#10b981" stopOpacity="0.22" />
                                  <stop offset="100%" stopColor="#10b981" stopOpacity="0.0" />
                                </linearGradient>
                                <linearGradient id="putVolAreaGrad" x1="0" y1="0" x2="0" y2="1">
                                  <stop offset="0%" stopColor="#ef4444" stopOpacity="0.18" />
                                  <stop offset="100%" stopColor="#ef4444" stopOpacity="0.0" />
                                </linearGradient>
                              </defs>
                              {/* Grid lines & Dual Ticks */}
                              {[0, 0.33, 0.66, 1].map((ratio, idx) => {
                                const y = padTop + plotH * (1 - ratio);
                                const val = minVol + rangeVol * ratio;
                                const pcrVal = minPCR + rangePCR * ratio;
                                return (
                                  <g key={idx}>
                                    <line x1={padLeft} x2={padLeft + plotW} y1={y} y2={y} stroke="rgba(255,255,255,0.06)" strokeDasharray="3 3" />
                                    <text x={padLeft - 8} y={y + 3.5} fill="#64748b" fontSize="10" fontFamily="monospace" textAnchor="end">
                                      {formatKMB(val)}
                                    </text>
                                    <text x={padLeft + plotW + 8} y={y + 3.5} fill="#38bdf8" fontSize="9" fontFamily="monospace" textAnchor="start">
                                      {pcrVal.toFixed(2)}
                                    </text>
                                  </g>
                                );
                              })}
                              {/* Trend Area Fills */}
                              <polygon points={callAreaPoints} fill="url(#callVolAreaGrad)" />
                              <polygon points={putAreaPoints} fill="url(#putVolAreaGrad)" />
                              {/* Continuous Trend Curves */}
                              <polyline points={callVolPoints} fill="none" stroke="#10b981" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" />
                              <polyline points={putVolPoints} fill="none" stroke="#ef4444" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" />
                              <polyline points={pcrPoints} fill="none" stroke="#38bdf8" strokeWidth="1.8" strokeDasharray="3 3" />
                              {/* Session Anchor Dots */}
                              {history.map((h, i) => (
                                <g key={i}>
                                  <circle cx={xPos(i)} cy={yVol(h.call_vol)} r={activeIdx === i ? 4.5 : 1.8} fill="#10b981" opacity={activeIdx === i ? 1 : 0.4} />
                                  <circle cx={xPos(i)} cy={yVol(h.put_vol)} r={activeIdx === i ? 4.5 : 1.8} fill="#ef4444" opacity={activeIdx === i ? 1 : 0.4} />
                                </g>
                              ))}
                              {/* Active session indicators */}
                              <circle cx={xPos(activeIdx)} cy={yVol(activeH.call_vol)} r="4.5" fill="#10b981" stroke="#ffffff" strokeWidth="1.8" />
                              <circle cx={xPos(activeIdx)} cy={yVol(activeH.put_vol)} r="4.5" fill="#ef4444" stroke="#ffffff" strokeWidth="1.8" />
                              <circle cx={xPos(activeIdx)} cy={yPCR(activeH.pcr_vol)} r="3.5" fill="#38bdf8" stroke="#ffffff" strokeWidth="1.5" />
                              {renderXAxis()}
                              {renderHoverOverlay()}
                            </svg>
                          </div>
                        </div>
                      );
                    };

                    // Quantitative 30-Day ATM IV vs 25-Delta Skew Directional Bias Engine for Active Session
                    const prevIdx5d = Math.max(0, activeIdx - 5);
                    const prevH5d = history[prevIdx5d] || activeH;
                    const iv5dChg = activeH.atm_iv_30d - prevH5d.atm_iv_30d;
                    const skew5dChg = activeH.skew_25d - prevH5d.skew_25d;
                    const minSk30 = Math.min(...history.map(h => h.skew_25d));
                    const maxSk30 = Math.max(...history.map(h => h.skew_25d));
                    const sessionSkewRank = maxSk30 > minSk30 ? ((activeH.skew_25d - minSk30) / (maxSk30 - minSk30)) * 100 : 50;

                    // Live ATM IV Direction Context (Session-Synced)
                    const minIv30 = Math.min(...history.map(h => h.atm_iv_30d));
                    const maxIv30 = Math.max(...history.map(h => h.atm_iv_30d));
                    const sessionIvRank = maxIv30 > minIv30 ? ((activeH.atm_iv_30d - minIv30) / (maxIv30 - minIv30)) * 100 : 50;
                    const ivTrendState = iv5dChg >= 1.5 ? 'EXPANDING' : (iv5dChg <= -1.5 ? 'CONTRACTING' : 'STABLE');
                    const netGexNow = Number(activeH.net_gex ?? deepAnalytics.greeks_matrix?.gamma?.net_gex_millions ?? 0);
                    const isPosGexNow = netGexNow >= 0;
                    const cwLvl = deepAnalytics.greeks_matrix?.gamma?.call_wall;
                    const pwLvl = deepAnalytics.greeks_matrix?.gamma?.put_wall;
                    const zgLvl = deepAnalytics.greeks_matrix?.gamma?.zero_gamma;
                    const isInvertedCallSkew = activeH.skew_25d < 0;
                    const fmtLvl = (val) => (val != null && isFinite(Number(val)) ? `$${Number(val).toFixed(2)}` : 'key level');

                    let ivSkewBias = {
                      badge: '⚖️ NEUTRAL SKEW',
                      short: '⚖️ NEUTRAL',
                      color: '#38bdf8',
                      bg: 'rgba(56, 189, 248, 0.14)',
                      border: 'rgba(56, 189, 248, 0.4)',
                      summary: 'Balanced 25Δ Put vs Call Volatility Surface',
                      detail: `25Δ Skew at ${activeH.skew_25d > 0 ? '+' : ''}${activeH.skew_25d.toFixed(2)}% (Rank ${sessionSkewRank.toFixed(0)}%) with ATM IV at ${activeH.atm_iv_30d.toFixed(1)}% (${iv5dChg >= 0 ? '+' : ''}${iv5dChg.toFixed(1)}% 5D) — balanced institutional hedging vs upside call demand.`
                    };

                    if (activeH.skew_25d < 0) {
                      ivSkewBias = {
                        badge: '🟢 BULLISH BIAS (Inverted Call Skew)',
                        short: '🟢 BULLISH BIAS',
                        color: '#10b981',
                        bg: 'rgba(16, 185, 129, 0.16)',
                        border: 'rgba(16, 185, 129, 0.5)',
                        summary: 'Aggressive Upside 25Δ Call IV > Put IV',
                        detail: `25Δ Skew is inverted at ${activeH.skew_25d.toFixed(2)}% (25Δ Call IV exceeds 25Δ Put IV) — institutions are bidding OTM upside calls over downside puts, forcing dealers to buy underlying shares (positive delta/gamma tailwind).`
                      };
                    } else if (sessionSkewRank <= 35 || (skew5dChg <= -0.8 && iv5dChg <= 0)) {
                      ivSkewBias = {
                        badge: '🟢 BULLISH BIAS (Put Skew Crush / Vanna Tailwind)',
                        short: '🟢 BULLISH BIAS',
                        color: '#10b981',
                        bg: 'rgba(16, 185, 129, 0.16)',
                        border: 'rgba(16, 185, 129, 0.5)',
                        summary: 'Put Fear Unwinding · Dealer Vanna Buy Support',
                        detail: `25Δ Skew compressed to bottom ${sessionSkewRank.toFixed(0)}% of 30D range (${skew5dChg >= 0 ? '+' : ''}${skew5dChg.toFixed(2)}% 5D) with ATM IV ${iv5dChg >= 0 ? '+' : ''}${iv5dChg.toFixed(1)}% — downside put hedges are decaying, forcing market makers to buy back short equity hedges.`
                      };
                    } else if (sessionSkewRank <= 55 && callVolPct >= 60) {
                      ivSkewBias = {
                        badge: '🟢 BULLISH BIAS (Call Flow + Contained Skew)',
                        short: '🟢 BULLISH BIAS',
                        color: '#34d399',
                        bg: 'rgba(52, 211, 153, 0.15)',
                        border: 'rgba(52, 211, 153, 0.45)',
                        summary: 'Controlled Skew + Dominant Call Buying',
                        detail: `25Δ Skew is well-contained (${activeH.skew_25d > 0 ? '+' : ''}${activeH.skew_25d.toFixed(2)}%, Rank ${sessionSkewRank.toFixed(0)}%) alongside ${callVolPct.toFixed(0)}% Call Volume dominance — constructive bullish options accumulation.`
                      };
                    } else if (sessionSkewRank >= 70 || (activeH.skew_25d >= 5.0 && skew5dChg >= 0.8 && iv5dChg > 0)) {
                      ivSkewBias = {
                        badge: '🔴 BEARISH BIAS (Steep Crash Put Skew)',
                        short: '🔴 BEARISH BIAS',
                        color: '#ef4444',
                        bg: 'rgba(239, 68, 68, 0.16)',
                        border: 'rgba(239, 68, 68, 0.5)',
                        summary: 'Heavy Institutional OTM Put Protection Bid',
                        detail: `25Δ Put Skew spiked to ${activeH.skew_25d > 0 ? '+' : ''}${activeH.skew_25d.toFixed(2)}% (30D Rank ${sessionSkewRank.toFixed(0)}%, 5D Δ ${skew5dChg >= 0 ? '+' : ''}${skew5dChg.toFixed(2)}%) with ATM IV at ${activeH.atm_iv_30d.toFixed(1)}% — institutions are paying a steep premium for 25Δ downside puts, creating dealer short-delta selling pressure.`
                      };
                    } else if (activeH.skew_25d >= 3.5 && callVolPct < 48) {
                      ivSkewBias = {
                        badge: '🔴 BEARISH / DEFENSIVE BIAS (Put Skew Bid)',
                        short: '🔴 BEARISH BIAS',
                        color: '#f87171',
                        bg: 'rgba(248, 113, 113, 0.15)',
                        border: 'rgba(248, 113, 113, 0.45)',
                        summary: 'Defensive Put Skew Premium + Put Flow Tilt',
                        detail: `25Δ Put IV trades +${activeH.skew_25d.toFixed(2)}% above 25Δ Call IV while Put Volume accounts for ${(100 - callVolPct).toFixed(0)}% of flow — options surface is tilted defensively toward downside protection.`
                      };
                    }

                    // 4. CHART: 30D ATM IV (%) vs 25-Delta Skew (Continuous Trend Curves)
                    const renderIVSkewChart = () => {
                      const ivs = history.map(h => h.atm_iv_30d);
                      const minIV = Math.floor(Math.min(...ivs) * 0.95);
                      const maxIV = Math.ceil(Math.max(...ivs) * 1.05);
                      const rangeIV = maxIV - minIV || 1;
                      const yIV = (val) => padTop + plotH - ((val - minIV) / rangeIV) * plotH;

                      const skews = history.map(h => h.skew_25d);
                      const absSkewMax = Math.max(...skews.map(s => Math.abs(s)), 10);
                      const zeroY = padTop + plotH / 2;
                      const ySkew = (val) => zeroY - (val / absSkewMax) * (plotH * 0.44);

                      const ivPoints = history.map((h, i) => `${xPos(i).toFixed(1)},${yIV(h.atm_iv_30d).toFixed(1)}`).join(' ');
                      const skewPoints = history.map((h, i) => `${xPos(i).toFixed(1)},${ySkew(h.skew_25d).toFixed(1)}`).join(' ');
                      const ivAreaPoints = `${xPos(0).toFixed(1)},${(padTop + plotH).toFixed(1)} ${ivPoints} ${xPos(N - 1).toFixed(1)},${(padTop + plotH).toFixed(1)}`;

                      return (
                        <div className="svg-chart-card">
                          <div className="svg-chart-title-bar" style={{ flexWrap: 'wrap', gap: '0.5rem' }}>
                            <div style={{ display: 'flex', alignItems: 'center', gap: '0.6rem', flexWrap: 'wrap' }}>
                              <span className="chart-title-text">
                                ⚡ 30-Day Constant-Maturity ATM IV (%) vs 25Δ Skew Curves
                              </span>
                              <span
                                style={{
                                  padding: '2px 9px',
                                  borderRadius: '6px',
                                  background: ivSkewBias.bg,
                                  border: `1px solid ${ivSkewBias.border}`,
                                  color: ivSkewBias.color,
                                  fontSize: '0.73rem',
                                  fontWeight: 800,
                                  fontFamily: 'monospace',
                                  letterSpacing: '0.02em'
                                }}
                                title={ivSkewBias.detail}
                              >
                                {ivSkewBias.badge}
                              </span>
                            </div>
                            <div className="chart-legend-items">
                              <span style={{ color: '#a855f7' }}>
                                — ATM IV: {activeH.atm_iv_30d.toFixed(1)}% ({iv5dChg >= 0 ? '+' : ''}{iv5dChg.toFixed(1)}% 5D)
                              </span>
                              <span style={{ color: '#f59e0b' }}>
                                — 25Δ Skew: {activeH.skew_25d > 0 ? '+' : ''}{activeH.skew_25d.toFixed(2)}% ({skew5dChg >= 0 ? '+' : ''}{skew5dChg.toFixed(2)}% 5D)
                              </span>
                              <span style={{ color: '#f87171', fontSize: '0.67rem' }}>▲ &gt;0% Put Skew</span>
                              <span style={{ color: '#10b981', fontSize: '0.67rem' }}>▼ &lt;0% Call Skew</span>
                            </div>
                          </div>

                          {/* Directional Regime Explanation Strip */}
                          <div
                            style={{
                              margin: '0 0.85rem 0.45rem',
                              padding: '0.4rem 0.7rem',
                              borderRadius: '6px',
                              background: ivSkewBias.bg,
                              borderLeft: `3px solid ${ivSkewBias.color}`,
                              fontSize: '0.73rem',
                              color: '#e2e8f0',
                              display: 'flex',
                              justifyContent: 'space-between',
                              alignItems: 'center',
                              flexWrap: 'wrap',
                              gap: '0.5rem'
                            }}
                          >
                            <span>
                              <strong style={{ color: ivSkewBias.color }}>{ivSkewBias.summary}:</strong> {ivSkewBias.detail}
                            </span>
                            <span style={{ fontFamily: 'monospace', fontSize: '0.69rem', color: '#94a3b8' }}>
                              Formula: 25Δ Skew = IV(25Δ Put) − IV(25Δ Call)
                            </span>
                          </div>

                          <div className="interactive-svg-container" onMouseLeave={() => setHoveredHistoryIndex(null)}>
                            <svg viewBox={`0 0 ${svgW} ${svgH}`} style={{ width: '100%', height: 'auto', display: 'block' }}>
                              <defs>
                                <linearGradient id="ivAreaGrad" x1="0" y1="0" x2="0" y2="1">
                                  <stop offset="0%" stopColor="#a855f7" stopOpacity="0.25" />
                                  <stop offset="100%" stopColor="#a855f7" stopOpacity="0.0" />
                                </linearGradient>
                              </defs>
                              {/* Grid lines & Left IV Ticks */}
                              {[0, 0.33, 0.66, 1].map((ratio, idx) => {
                                const y = padTop + plotH * (1 - ratio);
                                const ivVal = minIV + rangeIV * ratio;
                                return (
                                  <g key={idx}>
                                    <line x1={padLeft} x2={padLeft + plotW} y1={y} y2={y} stroke="rgba(255,255,255,0.06)" strokeDasharray="3 3" />
                                    <text x={padLeft - 8} y={y + 3.5} fill="#a855f7" fontSize="10" fontFamily="monospace" textAnchor="end">
                                      {ivVal.toFixed(0)}%
                                    </text>
                                  </g>
                                );
                              })}
                              {/* Skew Right-Axis Ticks (Clean, zero-overlap with plotted curves) */}
                              <text x={padLeft + plotW + 8} y={padTop + 10} fill="#f59e0b" fontSize="9" fontFamily="monospace" textAnchor="start">
                                +{absSkewMax.toFixed(0)}%
                              </text>
                              <line x1={padLeft} x2={padLeft + plotW} y1={zeroY} y2={zeroY} stroke="rgba(245, 158, 11, 0.35)" strokeDasharray="4 2" />
                              <text x={padLeft + plotW + 8} y={zeroY + 3.5} fill="#f59e0b" fontSize="9" fontFamily="monospace" textAnchor="start">
                                0% Skew
                              </text>
                              <text x={padLeft + plotW + 8} y={padTop + plotH - 2} fill="#f59e0b" fontSize="9" fontFamily="monospace" textAnchor="start">
                                -{absSkewMax.toFixed(0)}%
                              </text>
                              {/* IV Area & Lines */}
                              <polygon points={ivAreaPoints} fill="url(#ivAreaGrad)" />
                              <polyline points={ivPoints} fill="none" stroke="#a855f7" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" />
                              <polyline points={skewPoints} fill="none" stroke="#f59e0b" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
                              {/* Anchor dots */}
                              {history.map((h, i) => (
                                <g key={i}>
                                  <circle cx={xPos(i)} cy={yIV(h.atm_iv_30d)} r={activeIdx === i ? 4.5 : 1.8} fill="#a855f7" opacity={activeIdx === i ? 1 : 0.4} />
                                  <circle cx={xPos(i)} cy={ySkew(h.skew_25d)} r={activeIdx === i ? 3.5 : 1.5} fill="#f59e0b" opacity={activeIdx === i ? 1 : 0.4} />
                                </g>
                              ))}
                              {/* Active points */}
                              <circle cx={xPos(activeIdx)} cy={yIV(activeH.atm_iv_30d)} r="4.5" fill="#a855f7" stroke="#ffffff" strokeWidth="1.8" />
                              <circle cx={xPos(activeIdx)} cy={ySkew(activeH.skew_25d)} r="3.5" fill="#f59e0b" stroke="#ffffff" strokeWidth="1.5" />
                              {renderXAxis()}
                              {renderHoverOverlay()}
                            </svg>
                          </div>

                          {/* ATM IV Direction Scenario Guide: If ATM IV Goes UP vs DOWN */}
                          <div className="iv-impact-guide" data-testid="atm-iv-direction-guide">
                            <div className="iv-impact-header">
                              <span className="iv-impact-title">
                                ⚡ WHAT HAPPENS IF ATM IV MOVES? — {deepAnalytics.ticker} LIVE SCENARIO GUIDE
                              </span>
                              <div className="iv-impact-pills">
                                <span
                                  className="iv-impact-pill"
                                  style={{
                                    color: ivTrendState === 'EXPANDING' ? '#fda4af' : (ivTrendState === 'CONTRACTING' ? '#6ee7b7' : '#cbd5e1'),
                                    background: ivTrendState === 'EXPANDING' ? 'rgba(244, 63, 94, 0.16)' : (ivTrendState === 'CONTRACTING' ? 'rgba(16, 185, 129, 0.16)' : 'rgba(148, 163, 184, 0.14)'),
                                    borderColor: ivTrendState === 'EXPANDING' ? 'rgba(244, 63, 94, 0.45)' : (ivTrendState === 'CONTRACTING' ? 'rgba(16, 185, 129, 0.45)' : 'rgba(148, 163, 184, 0.3)')
                                  }}
                                >
                                  {ivTrendState === 'EXPANDING'
                                    ? `📈 5D IV UP (${iv5dChg >= 0 ? '+' : ''}${iv5dChg.toFixed(1)}v)`
                                    : (ivTrendState === 'CONTRACTING'
                                      ? `📉 5D IV DOWN (${iv5dChg.toFixed(1)}v)`
                                      : `➖ 5D IV FLAT (${iv5dChg >= 0 ? '+' : ''}${iv5dChg.toFixed(1)}v)`)}
                                </span>
                                <span className="iv-impact-pill muted">
                                  30D IV Rank: <strong>{sessionIvRank.toFixed(0)}%</strong>
                                </span>
                                <span
                                  className="iv-impact-pill"
                                  style={{
                                    color: isPosGexNow ? '#6ee7b7' : '#fda4af',
                                    background: isPosGexNow ? 'rgba(16, 185, 129, 0.12)' : 'rgba(244, 63, 94, 0.12)',
                                    borderColor: isPosGexNow ? 'rgba(16, 185, 129, 0.35)' : 'rgba(244, 63, 94, 0.35)'
                                  }}
                                >
                                  Net GEX: <strong>{formatSignedDollar(netGexNow, 'M', 2, true)}</strong>
                                </span>
                              </div>
                            </div>

                            <div className="iv-impact-grid">
                              {/* UP Scenario */}
                              <div className={`iv-impact-card iv-up ${ivTrendState === 'EXPANDING' ? 'active-now' : ''}`}>
                                <div className="iv-impact-card-head">
                                  <span className="iv-impact-card-title">📈 IF ATM IV GOES UP (Vol Expansion)</span>
                                  {ivTrendState === 'EXPANDING' && (
                                    <span className="iv-active-badge up">ACTIVE 5D TREND</span>
                                  )}
                                </div>
                                <ul className="iv-impact-list">
                                  <li>
                                    <strong>Dealer Flow (Vanna):</strong> Rising IV pushes OTM put deltas closer to −0.50, forcing dealers short puts to <strong>sell underlying shares</strong> into weakness (Vanna headwind).
                                    {isInvertedCallSkew && (
                                      <span className="iv-inline-note"> Exception active: 25Δ Call Skew is inverted, so rising IV can fuel an upside call-squeeze rally.</span>
                                    )}
                                  </li>
                                  <li>
                                    <strong>Tape &amp; GEX Impact:</strong>{' '}
                                    {isPosGexNow
                                      ? `Weakens the current +GEX cushion — intraday ranges widen and dips probe Zero Gamma (${fmtLvl(zgLvl)}) / Put Wall (${fmtLvl(pwLvl)}).`
                                      : `Supercharges the current -GEX short-gamma regime — sharp trend acceleration and wide swings toward Put Wall (${fmtLvl(pwLvl)}).`}
                                  </li>
                                  <li>
                                    <strong>Option Pricing (Vega):</strong> Both calls &amp; puts <strong>gain Vega value</strong>; expected move widens; short credit spreads &amp; naked options face mark-to-market heat.
                                  </li>
                                  <li>
                                    <strong>Playbook:</strong> Favor Long Debit Spreads, Put Spreads/Backspreads, or Long Straddles (when 30D IV Rank &lt; 50%). Avoid selling naked puts into accelerating IV.
                                  </li>
                                </ul>
                              </div>

                              {/* DOWN Scenario */}
                              <div className={`iv-impact-card iv-down ${ivTrendState === 'CONTRACTING' ? 'active-now' : ''}`}>
                                <div className="iv-impact-card-head">
                                  <span className="iv-impact-card-title">📉 IF ATM IV GOES DOWN (Vol Crush / Compression)</span>
                                  {ivTrendState === 'CONTRACTING' && (
                                    <span className="iv-active-badge down">ACTIVE 5D TREND</span>
                                  )}
                                </div>
                                <ul className="iv-impact-list">
                                  <li>
                                    <strong>Dealer Flow (Vanna Rally):</strong> Falling IV shrinks OTM put deltas toward 0, forcing dealers to <strong>buy back short equity hedges</strong> — mechanical <strong>Vanna buy-bid tailwind</strong> (steady bullish drift).
                                  </li>
                                  <li>
                                    <strong>Tape &amp; GEX Impact:</strong>{' '}
                                    {isPosGexNow
                                      ? `Reinforces the current +GEX Long Gamma pin — dips get absorbed and price grinds toward Call Wall (${fmtLvl(cwLvl)}) / Max Pain ($${activeH.max_pain.toFixed(2)}).`
                                      : `Dampens current -GEX instability — selling pressure eases and price stabilizes back toward Zero Gamma (${fmtLvl(zgLvl)}).`}
                                  </li>
                                  <li>
                                    <strong>Option Pricing (Vega Crush):</strong> Long OTM options <strong>bleed Vega value</strong> even if price drifts favorably (post-event crush); option sellers capture dual Theta + Vega decay.
                                  </li>
                                  <li>
                                    <strong>Playbook:</strong> Favor Short Put Credit Spreads, Iron Condors, Covered Calls, Calendar Spreads (sell front crush), or deep ITM (≥70Δ) debit spreads to limit Vega bleed.
                                  </li>
                                </ul>
                              </div>
                            </div>

                            <div className="iv-quad-strip">
                              <div className="iv-quad-item q-bull">
                                <span className="iv-quad-lbl">Price ↑ + IV ↓</span>
                                <span className="iv-quad-desc">Healthy Bull Grind (Vanna Bid)</span>
                              </div>
                              <div className="iv-quad-item q-bear">
                                <span className="iv-quad-lbl">Price ↓ + IV ↑</span>
                                <span className="iv-quad-desc">Panic Hedging (Vanna Sell)</span>
                              </div>
                              <div className="iv-quad-item q-sqz">
                                <span className="iv-quad-lbl">Price ↑ + IV ↑</span>
                                <span className="iv-quad-desc">Call Squeeze / Event Run-Up</span>
                              </div>
                              <div className="iv-quad-item q-drift">
                                <span className="iv-quad-lbl">Price ↓ + IV ↓</span>
                                <span className="iv-quad-desc">Controlled Drift / Put Unwind</span>
                              </div>
                            </div>
                          </div>
                        </div>
                      );
                    };

                    // 5. CHART: Dealer Net GEX Evolution (Piecewise Signed Curve: Emerald >= $0, Red < $0)
                    const renderGEXChart = () => {
                      const gexs = history.map(h => h.net_gex);
                      const absGexMax = Math.max(...gexs.map(g => Math.abs(g)), 1);
                      const zeroY = padTop + plotH / 2;
                      const yGEX = (val) => zeroY - (val / absGexMax) * (plotH * 0.44);
                      const isPosNow = activeH.net_gex >= 0;

                      // Build sign-exact line segments and area quads split cleanly at zero crossings
                      const segs = [];
                      for (let i = 0; i < N - 1; i++) {
                        const x1 = xPos(i), x2 = xPos(i + 1);
                        const v1 = history[i].net_gex, v2 = history[i + 1].net_gex;
                        const y1 = yGEX(v1), y2 = yGEX(v2);
                        if ((v1 >= 0 && v2 >= 0) || (v1 <= 0 && v2 <= 0)) {
                          const pos = (v1 + v2) >= 0;
                          segs.push({ x1, y1, x2, y2, pos });
                        } else {
                          const t = Math.abs(v1) / (Math.abs(v1) + Math.abs(v2));
                          const xz = x1 + t * (x2 - x1);
                          segs.push({ x1, y1, x2: xz, y2: zeroY, pos: v1 >= 0 });
                          segs.push({ x1: xz, y1: zeroY, x2, y2, pos: v2 >= 0 });
                        }
                      }

                      return (
                        <div className="svg-chart-card">
                          <div className="svg-chart-title-bar">
                            <span className="chart-title-text">
                              🛡️ Dealer Net Gamma (GEX) Trend Curve ($M per 1% move)
                            </span>
                            <div className="chart-legend-items">
                              <span style={{ color: '#10b981' }}>🟢 Long Gamma Cushion (&gt;$0)</span>
                              <span style={{ color: '#ef4444' }}>🔴 Short Gamma Accelerator (&lt;$0)</span>
                              <span style={{ color: isPosNow ? '#10b981' : '#f87171' }}>
                                Latest: {formatSignedDollar(activeH.net_gex, 'M', 2, true)}
                              </span>
                            </div>
                          </div>
                          <div className="interactive-svg-container" onMouseLeave={() => setHoveredHistoryIndex(null)}>
                            <svg viewBox={`0 0 ${svgW} ${svgH}`} style={{ width: '100%', height: 'auto', display: 'block' }}>
                              {/* Zero Axis */}
                              <line x1={padLeft} x2={padLeft + plotW} y1={zeroY} y2={zeroY} stroke="rgba(255, 255, 255, 0.35)" strokeWidth="1.2" strokeDasharray="4 2" />
                              <text x={padLeft - 8} y={zeroY + 3.5} fill="#94a3b8" fontSize="10" fontFamily="monospace" textAnchor="end">
                                $0
                              </text>
                              {/* Top tick */}
                              <text x={padLeft - 8} y={padTop + 10} fill="#10b981" fontSize="9" fontFamily="monospace" textAnchor="end">
                                +${absGexMax.toFixed(0)}M
                              </text>
                              {/* Bottom tick */}
                              <text x={padLeft - 8} y={padTop + plotH - 2} fill="#ef4444" fontSize="9" fontFamily="monospace" textAnchor="end">
                                -${absGexMax.toFixed(0)}M
                              </text>
                              {/* Strictly signed area shading & segments */}
                              {segs.map((sg, idx) => (
                                <g key={idx}>
                                  <polygon
                                    points={`${sg.x1.toFixed(1)},${zeroY.toFixed(1)} ${sg.x1.toFixed(1)},${sg.y1.toFixed(1)} ${sg.x2.toFixed(1)},${sg.y2.toFixed(1)} ${sg.x2.toFixed(1)},${zeroY.toFixed(1)}`}
                                    fill={sg.pos ? 'rgba(16, 185, 129, 0.22)' : 'rgba(239, 68, 68, 0.22)'}
                                  />
                                  <line
                                    x1={sg.x1}
                                    y1={sg.y1}
                                    x2={sg.x2}
                                    y2={sg.y2}
                                    stroke={sg.pos ? '#10b981' : '#ef4444'}
                                    strokeWidth="2.4"
                                    strokeLinecap="round"
                                  />
                                </g>
                              ))}
                              {/* Session Anchor Dots */}
                              {history.map((h, i) => (
                                <circle
                                  key={i}
                                  cx={xPos(i)}
                                  cy={yGEX(h.net_gex)}
                                  r={activeIdx === i ? 4.5 : 2}
                                  fill={h.net_gex >= 0 ? '#10b981' : '#ef4444'}
                                  stroke={activeIdx === i ? '#ffffff' : 'none'}
                                  strokeWidth={activeIdx === i ? 1.8 : 0}
                                  opacity={activeIdx === i ? 1 : 0.6}
                                />
                              ))}
                              {/* Active session glowing dot */}
                              <circle
                                cx={xPos(activeIdx)}
                                cy={yGEX(activeH.net_gex)}
                                r="5"
                                fill={isPosNow ? '#10b981' : '#ef4444'}
                                stroke="#ffffff"
                                strokeWidth="2"
                              />
                              {renderXAxis()}
                              {renderHoverOverlay()}
                            </svg>
                          </div>
                        </div>
                      );
                    };

                    return (
                      <div className="trends-chart-container">
                        {/* 1. SYNCHRONIZED MULTI-PARAMETER HUD */}
                        <div className="trends-hud-card">
                          <div className="hud-header">
                            <div className="hud-date-group">
                              <Calendar size={15} color="#38bdf8" />
                              <span className="hud-date-val">{activeH.date}</span>
                              {isLatest ? (
                                <span className="hud-live-tag">LATEST TRADING SESSION</span>
                              ) : (
                                <span className="hud-session-tag">Session {activeIdx + 1} of {N}</span>
                              )}
                            </div>
                            <span className="hud-hint">Hover anywhere across the charts to inspect that session</span>
                          </div>

                          <div className="hud-metrics-grid cols-5">
                            <div className="hud-stat-box">
                              <span className="hud-lbl">Spot vs Max Pain</span>
                              <div className="hud-val-row">
                                <span className="hud-primary-val font-mono">${activeH.spot_price.toFixed(2)}</span>
                                <span className="hud-sub-val" style={{ color: '#fbbf24' }}>Pain: ${activeH.max_pain.toFixed(2)}</span>
                              </div>
                              <span className="hud-note" style={{ color: painDiff >= 0 ? '#10b981' : '#f87171' }}>
                                {painDiff >= 0 ? `+$${painDiff.toFixed(2)} (+${painDiffPct.toFixed(1)}%)` : `-$${Math.abs(painDiff).toFixed(2)} (${painDiffPct.toFixed(1)}%)`}
                              </span>
                            </div>

                            <div className="hud-stat-box">
                              <span className="hud-lbl">Open Interest (OI)</span>
                              <div className="hud-val-row">
                                <span className="hud-primary-val font-mono">{formatKMB(activeH.total_oi)}</span>
                                <span className="hud-sub-val" style={{ color: '#f59e0b' }}>PCR: {activeH.pcr_oi?.toFixed(2) || '1.00'}</span>
                              </div>
                              <div className="hud-duo-bar">
                                <span style={{ color: '#10b981' }}>C: {formatKMB(activeH.call_oi)} ({callOIPct.toFixed(0)}%)</span>
                                <span style={{ color: '#ef4444' }}>P: {formatKMB(activeH.put_oi)} ({putOIPct.toFixed(0)}%)</span>
                              </div>
                            </div>

                            <div className="hud-stat-box">
                              <span className="hud-lbl">Options Volume Flow</span>
                              <div className="hud-val-row">
                                <span className="hud-primary-val font-mono">{formatKMB(activeH.total_vol)}</span>
                                <span className="hud-sub-val" style={{ color: '#38bdf8' }}>PCR: {activeH.pcr_vol?.toFixed(2) || '1.00'}</span>
                              </div>
                              <div className="hud-duo-bar">
                                <span style={{ color: '#10b981' }}>C: {formatKMB(activeH.call_vol)} ({callVolPct.toFixed(0)}%)</span>
                                <span style={{ color: '#ef4444' }}>P: {formatKMB(activeH.put_vol)} ({(100 - callVolPct).toFixed(0)}%)</span>
                              </div>
                            </div>

                            <div className="hud-stat-box" title={ivSkewBias.detail}>
                              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '4px' }}>
                                <span className="hud-lbl">ATM IV (%) &amp; 25Δ Skew</span>
                                <span
                                  style={{
                                    fontSize: '0.62rem',
                                    fontWeight: 800,
                                    fontFamily: 'monospace',
                                    padding: '1px 5px',
                                    borderRadius: '4px',
                                    background: ivSkewBias.bg,
                                    border: `1px solid ${ivSkewBias.border}`,
                                    color: ivSkewBias.color
                                  }}
                                >
                                  {ivSkewBias.short}
                                </span>
                              </div>
                              <div className="hud-val-row">
                                <span className="hud-primary-val font-mono" style={{ color: '#a855f7' }}>{activeH.atm_iv_30d.toFixed(1)}%</span>
                                <span className="hud-sub-val" style={{ color: activeH.skew_25d > 0 ? '#f87171' : '#10b981' }}>
                                  Skew: {activeH.skew_25d > 0 ? '+' : ''}{activeH.skew_25d.toFixed(2)}%
                                </span>
                              </div>
                              <span className="hud-note" style={{ color: ivSkewBias.color }}>
                                {ivSkewBias.summary}
                              </span>
                            </div>

                            <div className="hud-stat-box">
                              <span className="hud-lbl">Dealer Net GEX</span>
                              <div className="hud-val-row">
                                <span className="hud-primary-val font-mono" style={{ color: activeH.net_gex >= 0 ? '#10b981' : '#f87171' }}>
                                  {formatSignedDollar(activeH.net_gex, 'M', 2, true)}
                                </span>
                              </div>
                              <span className="hud-note" style={{ color: activeH.net_gex >= 0 ? '#10b981' : '#f87171' }}>
                                {activeH.net_gex >= 0 ? '🛡️ Long Gamma Cushion' : '🌪️ Short Gamma Accelerator'}
                              </span>
                            </div>
                          </div>
                        </div>

                        {/* 2. PARAMETER VIEW SELECTOR */}
                        <div className="trend-subtabs">
                          <button 
                            className={`subtab-btn ${trendViewMode === 'all' ? 'active' : ''}`}
                            onClick={() => setTrendViewMode('all')}
                          >
                            🎛️ All Parameters (Matrix Grid)
                          </button>
                          <button 
                            className={`subtab-btn ${trendViewMode === 'price_pain' ? 'active' : ''}`}
                            onClick={() => setTrendViewMode('price_pain')}
                          >
                            💵 Spot Price vs Max Pain
                          </button>
                          <button 
                            className={`subtab-btn ${trendViewMode === 'oi' ? 'active' : ''}`}
                            onClick={() => setTrendViewMode('oi')}
                          >
                            ⚖️ Open Interest (Calls vs Puts)
                          </button>
                          <button 
                            className={`subtab-btn ${trendViewMode === 'vol' ? 'active' : ''}`}
                            onClick={() => setTrendViewMode('vol')}
                          >
                            🌊 Volume Flow (Calls vs Puts)
                          </button>
                          <button 
                            className={`subtab-btn ${trendViewMode === 'iv_skew' ? 'active' : ''}`}
                            onClick={() => setTrendViewMode('iv_skew')}
                          >
                            ⚡ ATM IV (%) vs 25Δ Skew
                          </button>
                          <button 
                            className={`subtab-btn ${trendViewMode === 'gex' ? 'active' : ''}`}
                            onClick={() => setTrendViewMode('gex')}
                          >
                            🛡️ Dealer Net GEX Evolution
                          </button>
                        </div>

                        {/* 3. CHART RENDERING CONTAINER */}
                        <div className="trends-multi-grid">
                          {(trendViewMode === 'all' || trendViewMode === 'price_pain') && renderPriceMaxPainChart()}
                          {(trendViewMode === 'all' || trendViewMode === 'oi') && renderOIChart()}
                          {(trendViewMode === 'all' || trendViewMode === 'vol') && renderVolumeChart()}
                          {(trendViewMode === 'all' || trendViewMode === 'iv_skew') && renderIVSkewChart()}
                          {(trendViewMode === 'all' || trendViewMode === 'gex') && renderGEXChart()}
                        </div>
                      </div>
                    );
                  })()}


                  {/* TAB 4: STRIKE-LEVEL GEX & DEX CURVE */}
                  {modalTab === 'strike_curve' && deepAnalytics && (() => {
                    let strikes = deepAnalytics.strike_distribution || [];
                    const spot = deepAnalytics.spot_price || 0;
                    
                    // High-fidelity fallback corridor if live chain is still hydrating
                    if (!strikes.length && spot > 0) {
                      const callWall = deepAnalytics.greeks_matrix?.gamma?.call_wall || (spot * 1.05);
                      const putWall = deepAnalytics.greeks_matrix?.gamma?.put_wall || (spot * 0.95);
                      const zeroGamma = deepAnalytics.greeks_matrix?.gamma?.zero_gamma || spot;
                      const maxPain = deepAnalytics.greeks_matrix?.charm_theta?.max_pain || spot;
                      const netGex = deepAnalytics.greeks_matrix?.gamma?.net_gex_millions || 5.0;
                      const netDex = deepAnalytics.greeks_matrix?.delta?.net_dex_millions || 15.0;
                      const step = spot > 200 ? 5 : (spot > 50 ? 2.5 : 1);
                      const baseMin = Math.floor((spot * 0.88) / step) * step;
                      const baseMax = Math.ceil((spot * 1.12) / step) * step;
                      const synth = [];
                      for (let st = baseMin; st <= baseMax; st += step) {
                        const dist = (st - spot) / spot;
                        const gVal = netGex * Math.exp(-0.5 * Math.pow(dist / 0.05, 2)) * (st >= spot ? 0.6 : -0.4);
                        const dVal = netDex * (1 / (1 + Math.exp(-dist * 20)) - 0.5) * 2;
                        synth.push({
                          strike: st,
                          net_gex: Math.round(gVal * 10) / 10,
                          call_gex: Math.max(0, Math.round(gVal * 1.2 * 10) / 10),
                          put_gex: Math.min(0, Math.round(-Math.abs(gVal) * 0.8 * 10) / 10),
                          net_dex: Math.round(dVal * 10) / 10,
                          call_oi: Math.round(Math.max(500, 10000 * Math.exp(-Math.abs(dist) * 12))),
                          put_oi: Math.round(Math.max(500, 8000 * Math.exp(-Math.abs(dist) * 12))),
                          call_vol: Math.round(Math.max(100, 2000 * Math.exp(-Math.abs(dist) * 15))),
                          put_vol: Math.round(Math.max(100, 1500 * Math.exp(-Math.abs(dist) * 15))),
                          is_spot: Math.abs(st - spot) < step,
                          is_call_wall: Math.abs(st - callWall) < step,
                          is_put_wall: Math.abs(st - putWall) < step,
                          is_zero_gamma: Math.abs(st - zeroGamma) < step,
                          is_max_pain: Math.abs(st - maxPain) < step
                        });
                      }
                      strikes = synth;
                    }

                    if (!strikes.length) {
                      return <div style={{ padding: '3rem', textAlign: 'center', color: '#94a3b8' }}>Generating strike distribution...</div>;
                    }

                    const activeStrike = hoveredStrike || strikes.find(s => s.is_spot) || strikes[Math.floor(strikes.length / 2)];
                    const M = strikes.length;

                    // Chart dimensions & multi-lane collision-free marker pills (up to 4 vertical lanes if strikes coincide)
                    const svgW = 840;
                    const padLeft = 72;
                    const padRight = 76;
                    const padBottom = 36;
                    const plotW = svgW - padLeft - padRight;
                    const colW = plotW / M;
                    const barW = Math.max(3.5, colW * 0.65);
                    const xStrike = (i) => padLeft + i * colW + colW / 2;

                    const rawMarkers = [];
                    strikes.forEach((s, i) => {
                      const rx = xStrike(i);
                      if (s.is_spot) rawMarkers.push({ key: `spot-${i}`, rawX: rx, label: `SPOT $${spot.toFixed(1)}`, w: 68, fill: '#38bdf8', text: '#0f172a', stroke: '#38bdf8', dash: '4 2', prio: 1 });
                      if (s.is_call_wall) rawMarkers.push({ key: `cw-${i}`, rawX: rx, label: 'CALL WALL', w: 58, fill: '#10b981', text: '#052e16', stroke: '#10b981', dash: '3 3', prio: 2 });
                      if (s.is_put_wall) rawMarkers.push({ key: `pw-${i}`, rawX: rx, label: 'PUT WALL', w: 54, fill: '#ef4444', text: '#ffffff', stroke: '#ef4444', dash: '3 3', prio: 2 });
                      if (s.is_zero_gamma && !s.is_spot && !s.is_call_wall && !s.is_put_wall) rawMarkers.push({ key: `zg-${i}`, rawX: rx, label: 'ZERO GEX', w: 52, fill: '#fbbf24', text: '#451a03', stroke: '#fbbf24', dash: '2 2', prio: 3 });
                    });
                    rawMarkers.sort((a, b) => a.rawX - b.rawX || a.prio - b.prio);
                    const laneLastX = [-999, -999, -999, -999];
                    let maxLaneUsed = 0;
                    const markerLayouts = rawMarkers.map((m) => {
                      const cx = Math.min(padLeft + plotW - m.w / 2, Math.max(padLeft + m.w / 2, m.rawX));
                      let lane = 0;
                      while (lane < laneLastX.length - 1 && (cx - m.w / 2 - 6) < laneLastX[lane]) {
                        lane++;
                      }
                      laneLastX[lane] = Math.max(laneLastX[lane], cx + m.w / 2);
                      if (lane > maxLaneUsed) maxLaneUsed = lane;
                      const pillY = 6 + lane * 19;
                      return { ...m, cx, pillY };
                    });
                    const padTop = Math.max(48, 10 + (maxLaneUsed + 1) * 19);
                    const svgH = 218 + padTop;
                    const plotH = svgH - padTop - padBottom;
                    const zeroY = padTop + plotH / 2;

                    // Normalization
                    const absMaxGex = Math.max(...strikes.map(s => Math.max(Math.abs(s.net_gex), Math.abs(s.call_gex), Math.abs(s.put_gex)))) || 1;
                    const absMaxDex = Math.max(...strikes.map(s => Math.abs(s.net_dex))) || 1;
                    const maxOI = Math.max(...strikes.map(s => Math.max(s.call_oi, s.put_oi))) || 1;

                    const yGex = (val) => zeroY - (val / absMaxGex) * (plotH * 0.44);
                    const yDex = (val) => zeroY - (val / absMaxDex) * (plotH * 0.44);
                    const yOI = (val) => padTop + plotH - (val / maxOI) * plotH;

                    const dexPoints = strikes.map((s, i) => `${xStrike(i).toFixed(1)},${yDex(s.net_dex).toFixed(1)}`).join(' ');

                    // Precompute collision-free X-axis strike labels (min 48px separation)
                    const labelIndices = new Set();
                    const placedLabelX = [];
                    strikes.forEach((s, i) => {
                      if (s.is_spot || s.is_call_wall || s.is_put_wall) {
                        const x = xStrike(i);
                        if (placedLabelX.every(px => Math.abs(px - x) >= 44)) {
                          labelIndices.add(i);
                          placedLabelX.push(x);
                        }
                      }
                    });
                    strikes.forEach((s, i) => {
                      const x = xStrike(i);
                      if (placedLabelX.every(px => Math.abs(px - x) >= 48)) {
                        labelIndices.add(i);
                        placedLabelX.push(x);
                      }
                    });

                    return (
                      <div className="strike-curve-container">
                        {/* 1. STRIKE HUD INSPECTOR */}
                        <div className="trends-hud-card">
                          <div className="hud-header">
                            <div className="hud-date-group">
                              <Crosshair size={16} color="#38bdf8" />
                              <span className="hud-date-val" style={{ fontSize: '1.1rem', color: '#f8fafc' }}>
                                Strike ${activeStrike.strike.toFixed(activeStrike.strike % 1 === 0 ? 0 : 2)}
                              </span>
                              <div style={{ display: 'flex', gap: '5px', flexWrap: 'wrap' }}>
                                {activeStrike.is_spot && <span className="hud-live-tag" style={{ background: 'rgba(56, 189, 248, 0.2)', color: '#38bdf8', borderColor: 'rgba(56, 189, 248, 0.4)' }}>🔵 SPOT PRICE</span>}
                                {activeStrike.is_call_wall && <span className="hud-live-tag" style={{ background: 'rgba(16, 185, 129, 0.25)', color: '#34d399', borderColor: 'rgba(16, 185, 129, 0.5)' }}>🟢 CALL WALL (RESISTANCE)</span>}
                                {activeStrike.is_put_wall && <span className="hud-live-tag" style={{ background: 'rgba(239, 68, 68, 0.25)', color: '#f87171', borderColor: 'rgba(239, 68, 68, 0.5)' }}>🔴 PUT WALL (SUPPORT)</span>}
                                {activeStrike.is_zero_gamma && <span className="hud-live-tag" style={{ background: 'rgba(245, 158, 11, 0.25)', color: '#fbbf24', borderColor: 'rgba(245, 158, 11, 0.5)' }}>🟡 ZERO GAMMA FLIP</span>}
                                {activeStrike.is_max_pain && <span className="hud-live-tag" style={{ background: 'rgba(168, 85, 247, 0.25)', color: '#c084fc', borderColor: 'rgba(168, 85, 247, 0.5)' }}>🧲 MAX PAIN</span>}
                              </div>
                            </div>
                            <span className="hud-hint">Hover over any strike bar below to inspect strike Greeks &amp; positioning</span>
                          </div>

                          <div className="hud-metrics-grid cols-4">
                            <div className="hud-stat-box">
                              <span className="hud-lbl">Net Gamma Exposure (GEX)</span>
                              <div className="hud-val-row">
                                <span className="hud-primary-val font-mono" style={{ color: activeStrike.net_gex >= 0 ? '#10b981' : '#f87171' }}>
                                  {formatSignedDollar(activeStrike.net_gex, 'M', 2, true)}
                                </span>
                              </div>
                              <div className="hud-duo-bar">
                                <span style={{ color: '#10b981' }}>Call GEX: +${Math.abs(activeStrike.call_gex).toFixed(2)}M</span>
                                <span style={{ color: '#f87171' }}>Put GEX: -${Math.abs(activeStrike.put_gex).toFixed(2)}M</span>
                              </div>
                            </div>

                            <div className="hud-stat-box">
                              <span className="hud-lbl">Net Delta Exposure (DEX)</span>
                              <div className="hud-val-row">
                                <span className="hud-primary-val font-mono" style={{ color: activeStrike.net_dex >= 0 ? '#38bdf8' : '#fb923c' }}>
                                  {formatSignedDollar(activeStrike.net_dex, 'M', 2, true)}
                                </span>
                              </div>
                              <span className="hud-note" style={{ color: activeStrike.net_dex >= 0 ? '#38bdf8' : '#fb923c' }}>
                                {activeStrike.net_dex >= 0 ? 'Dealers Long Shares (Delta Buffer)' : 'Dealers Short Shares (Delta Bleed)'}
                              </span>
                            </div>

                            <div className="hud-stat-box">
                              <span className="hud-lbl">Open Interest Distribution</span>
                              <div className="hud-val-row">
                                <span className="hud-primary-val font-mono">{formatKMB(activeStrike.call_oi + activeStrike.put_oi)}</span>
                                <span className="hud-sub-val" style={{ color: '#f59e0b' }}>
                                  PCR: {activeStrike.call_oi > 0 ? (activeStrike.put_oi / activeStrike.call_oi).toFixed(2) : '1.00'}
                                </span>
                              </div>
                              <div className="hud-duo-bar">
                                <span style={{ color: '#10b981' }}>Calls: {formatKMB(activeStrike.call_oi)}</span>
                                <span style={{ color: '#ef4444' }}>Puts: {formatKMB(activeStrike.put_oi)}</span>
                              </div>
                            </div>

                            <div className="hud-stat-box">
                              <span className="hud-lbl">Volume Flow by Strike</span>
                              <div className="hud-val-row">
                                <span className="hud-primary-val font-mono">{formatKMB(activeStrike.call_vol + activeStrike.put_vol)}</span>
                                <span className="hud-sub-val" style={{ color: '#38bdf8' }}>
                                  PCR: {activeStrike.call_vol > 0 ? (activeStrike.put_vol / activeStrike.call_vol).toFixed(2) : '1.00'}
                                </span>
                              </div>
                              <div className="hud-duo-bar">
                                <span style={{ color: '#10b981' }}>Calls: {formatKMB(activeStrike.call_vol)}</span>
                                <span style={{ color: '#ef4444' }}>Puts: {formatKMB(activeStrike.put_vol)}</span>
                              </div>
                            </div>
                          </div>
                        </div>

                        {/* 2. STRIKE VIEW SELECTOR */}
                        <div className="trend-subtabs">
                          <button 
                            className={`subtab-btn ${strikeViewMode === 'dual_gex_dex' ? 'active' : ''}`}
                            onClick={() => setStrikeViewMode('dual_gex_dex')}
                          >
                            🛡️ Dual GEX Bars & DEX Curve Overlay
                          </button>
                          <button 
                            className={`subtab-btn ${strikeViewMode === 'call_put_gex' ? 'active' : ''}`}
                            onClick={() => setStrikeViewMode('call_put_gex')}
                          >
                            📊 Call GEX vs Put GEX (Bipolar Strike Gamma)
                          </button>
                          <button 
                            className={`subtab-btn ${strikeViewMode === 'dex' ? 'active' : ''}`}
                            onClick={() => setStrikeViewMode('dex')}
                          >
                            ⚡ Net Delta Exposure (DEX Profile)
                          </button>
                          <button 
                            className={`subtab-btn ${strikeViewMode === 'oi' ? 'active' : ''}`}
                            onClick={() => setStrikeViewMode('oi')}
                          >
                            ⚖️ Open Interest Distribution (Call OI vs Put OI)
                          </button>
                        </div>

                        {/* 3. PURE SVG STRIKE GEX & DEX CHART */}
                        <div className="svg-chart-card">
                          <div className="svg-chart-title-bar">
                            <span className="chart-title-text">
                              {strikeViewMode === 'dual_gex_dex' && '🛡️ Strike Net Gamma (GEX Bars) & Dealer Delta (DEX Curve)'}
                              {strikeViewMode === 'call_put_gex' && '📊 Call Gamma (Long Dealers) vs Put Gamma (Short Dealers)'}
                              {strikeViewMode === 'dex' && '⚡ Dealer Delta Obligations (DEX Profile in $ Millions)'}
                              {strikeViewMode === 'oi' && '⚖️ Contract Open Interest Concentration by Strike'}
                            </span>
                            <div className="chart-legend-items">
                              {strikeViewMode === 'dual_gex_dex' && (
                                <>
                                  <span style={{ color: '#10b981' }}>■ Net GEX (+)</span>
                                  <span style={{ color: '#ef4444' }}>■ Net GEX (-)</span>
                                  <span style={{ color: '#38bdf8' }}>— Net DEX Curve ({formatSignedDollar(activeStrike.net_dex, 'M', 1, true)})</span>
                                </>
                              )}
                              {strikeViewMode === 'call_put_gex' && (
                                <>
                                  <span style={{ color: '#10b981' }}>■ Call GEX (+${activeStrike.call_gex.toFixed(1)}M)</span>
                                  <span style={{ color: '#ef4444' }}>■ Put GEX (-${Math.abs(activeStrike.put_gex).toFixed(1)}M)</span>
                                </>
                              )}
                              {strikeViewMode === 'dex' && (
                                <span style={{ color: '#38bdf8' }}>■ Dealer Net Delta: {formatSignedDollar(activeStrike.net_dex, 'M', 1, true)}</span>
                              )}
                              {strikeViewMode === 'oi' && (
                                <>
                                  <span style={{ color: '#10b981' }}>■ Call OI: {formatKMB(activeStrike.call_oi)}</span>
                                  <span style={{ color: '#ef4444' }}>■ Put OI: {formatKMB(activeStrike.put_oi)}</span>
                                </>
                              )}
                            </div>
                          </div>

                          <div className="interactive-svg-container" onMouseLeave={() => setHoveredStrike(null)}>
                            <svg viewBox={`0 0 ${svgW} ${svgH}`} style={{ width: '100%', height: 'auto', display: 'block' }}>
                              <defs>
                                <linearGradient id="dexLineGrad" x1="0" y1="0" x2="1" y2="0">
                                  <stop offset="0%" stopColor="#38bdf8" />
                                  <stop offset="100%" stopColor="#00E676" />
                                </linearGradient>
                              </defs>

                              {/* Zero Axis */}
                              {strikeViewMode !== 'oi' && (
                                <>
                                  <line x1={padLeft} x2={padLeft + plotW} y1={zeroY} y2={zeroY} stroke="rgba(255, 255, 255, 0.25)" strokeWidth="1.2" />
                                  <text x={padLeft - 8} y={zeroY + 3.5} fill="#94a3b8" fontSize="10" fontFamily="monospace" textAnchor="end">
                                    $0
                                  </text>
                                  <text x={padLeft - 8} y={padTop + 10} fill="#10b981" fontSize="9" fontFamily="monospace" textAnchor="end">
                                    +${absMaxGex.toFixed(0)}M
                                  </text>
                                  <text x={padLeft - 8} y={padTop + plotH - 2} fill="#ef4444" fontSize="9" fontFamily="monospace" textAnchor="end">
                                    -${absMaxGex.toFixed(0)}M
                                  </text>
                                  {(strikeViewMode === 'dual_gex_dex' || strikeViewMode === 'dex') && (
                                    <>
                                      <text x={padLeft + plotW + 8} y={padTop + 10} fill="#38bdf8" fontSize="9" fontFamily="monospace" textAnchor="start">
                                        +${absMaxDex.toFixed(0)}M DEX
                                      </text>
                                      <text x={padLeft + plotW + 8} y={padTop + plotH - 2} fill="#fb923c" fontSize="9" fontFamily="monospace" textAnchor="start">
                                        -${absMaxDex.toFixed(0)}M DEX
                                      </text>
                                    </>
                                  )}
                                </>
                              )}

                              {strikeViewMode === 'oi' && (
                                [0, 0.33, 0.66, 1].map((ratio, idx) => {
                                  const y = padTop + plotH * (1 - ratio);
                                  const val = maxOI * ratio;
                                  return (
                                    <g key={idx}>
                                      <line x1={padLeft} x2={padLeft + plotW} y1={y} y2={y} stroke="rgba(255,255,255,0.06)" strokeDasharray="3 3" />
                                      <text x={padLeft - 8} y={y + 3.5} fill="#64748b" fontSize="10" fontFamily="monospace" textAnchor="end">
                                        {formatKMB(val)}
                                      </text>
                                    </g>
                                  );
                                })
                              )}

                              {/* BARS: Dual GEX Bars */}
                              {strikeViewMode === 'dual_gex_dex' && strikes.map((s, i) => {
                                const barH = (Math.abs(s.net_gex) / absMaxGex) * (plotH * 0.44);
                                const isPos = s.net_gex >= 0;
                                const barY = isPos ? (zeroY - barH) : zeroY;
                                const xCenter = padLeft + i * colW + (colW - barW) / 2;
                                const isAct = activeStrike.strike === s.strike;

                                return (
                                  <rect
                                    key={i}
                                    x={xCenter}
                                    y={barY}
                                    width={barW}
                                    height={Math.max(2, barH)}
                                    fill={isPos ? '#10b981' : '#ef4444'}
                                    rx="1.5"
                                    opacity={isAct ? 1 : 0.8}
                                  />
                                );
                              })}

                              {/* BARS: Call GEX vs Put GEX */}
                              {strikeViewMode === 'call_put_gex' && strikes.map((s, i) => {
                                const callH = (Math.abs(s.call_gex) / absMaxGex) * (plotH * 0.44);
                                const putH = (Math.abs(s.put_gex) / absMaxGex) * (plotH * 0.44);
                                const xCenter = padLeft + i * colW + (colW - barW) / 2;
                                const isAct = activeStrike.strike === s.strike;

                                return (
                                  <g key={i} opacity={isAct ? 1 : 0.8}>
                                    <rect x={xCenter} y={zeroY - callH} width={barW} height={Math.max(2, callH)} fill="#10b981" rx="1.5" />
                                    <rect x={xCenter} y={zeroY} width={barW} height={Math.max(2, putH)} fill="#ef4444" rx="1.5" />
                                  </g>
                                );
                              })}

                              {/* BARS: Net DEX */}
                              {strikeViewMode === 'dex' && strikes.map((s, i) => {
                                const barH = (Math.abs(s.net_dex) / absMaxDex) * (plotH * 0.44);
                                const isPos = s.net_dex >= 0;
                                const barY = isPos ? (zeroY - barH) : zeroY;
                                const xCenter = padLeft + i * colW + (colW - barW) / 2;
                                const isAct = activeStrike.strike === s.strike;

                                return (
                                  <rect
                                    key={i}
                                    x={xCenter}
                                    y={barY}
                                    width={barW}
                                    height={Math.max(2, barH)}
                                    fill={isPos ? '#38bdf8' : '#fb923c'}
                                    rx="1.5"
                                    opacity={isAct ? 1 : 0.8}
                                  />
                                );
                              })}

                              {/* BARS: Call OI vs Put OI */}
                              {strikeViewMode === 'oi' && strikes.map((s, i) => {
                                const callH = (s.call_oi / maxOI) * plotH;
                                const putH = (s.put_oi / maxOI) * plotH;
                                const halfW = barW * 0.48;
                                const xCenter = padLeft + i * colW + colW / 2;
                                const isAct = activeStrike.strike === s.strike;

                                return (
                                  <g key={i} opacity={isAct ? 1 : 0.8}>
                                    <rect x={xCenter - halfW - 0.5} y={padTop + plotH - callH} width={halfW} height={Math.max(2, callH)} fill="#10b981" rx="1.5" />
                                    <rect x={xCenter + 0.5} y={padTop + plotH - putH} width={halfW} height={Math.max(2, putH)} fill="#ef4444" rx="1.5" />
                                  </g>
                                );
                              })}

                              {/* DEX CURVE OVERLAY (For Dual Mode) */}
                              {strikeViewMode === 'dual_gex_dex' && (
                                <>
                                  <polyline
                                    points={dexPoints}
                                    fill="none"
                                    stroke="#38bdf8"
                                    strokeWidth="2.2"
                                    strokeLinecap="round"
                                    strokeLinejoin="round"
                                  />
                                  <circle
                                    cx={xStrike(strikes.findIndex(s => s.strike === activeStrike.strike))}
                                    cy={yDex(activeStrike.net_dex)}
                                    r="4.5"
                                    fill="#38bdf8"
                                    stroke="#ffffff"
                                    strokeWidth="1.8"
                                  />
                                </>
                              )}

                              {/* COLLISION-FREE 2-LANE KEY LEVEL MARKERS */}
                              {markerLayouts.map((m) => (
                                <g key={m.key}>
                                  <line x1={m.rawX} x2={m.rawX} y1={padTop} y2={padTop + plotH} stroke={m.stroke} strokeWidth="1.8" strokeDasharray={m.dash} />
                                  <rect x={m.cx - m.w / 2} y={m.pillY} width={m.w} height="15" rx="3" fill={m.fill} />
                                  <text x={m.cx} y={m.pillY + 10.5} fill={m.text} fontSize="8" fontWeight="800" textAnchor="middle">{m.label}</text>
                                </g>
                              ))}

                              {/* COLLISION-FREE X-AXIS LABELS */}
                              {strikes.map((s, i) => {
                                if (!labelIndices.has(i)) return null;
                                return (
                                  <text
                                    key={`label-${i}`}
                                    x={xStrike(i)}
                                    y={padTop + plotH + 18}
                                    fill={s.is_spot ? '#38bdf8' : (s.is_call_wall ? '#10b981' : (s.is_put_wall ? '#ef4444' : '#94a3b8'))}
                                    fontSize={s.is_spot || s.is_call_wall || s.is_put_wall ? '10' : '9'}
                                    fontWeight={s.is_spot || s.is_call_wall || s.is_put_wall ? '800' : '500'}
                                    fontFamily="monospace"
                                    textAnchor="middle"
                                  >
                                    ${s.strike.toFixed(s.strike % 1 === 0 ? 0 : 1)}
                                  </text>
                                );
                              })}

                              {/* HOVER OVERLAY RECTS */}
                              {strikes.map((s, i) => (
                                <rect
                                  key={`trigger-${i}`}
                                  x={padLeft + i * colW}
                                  y={padTop}
                                  width={colW}
                                  height={plotH}
                                  fill="transparent"
                                  style={{ cursor: 'pointer' }}
                                  onMouseEnter={() => setHoveredStrike(s)}
                                />
                              ))}
                            </svg>
                          </div>
                        </div>
                      </div>
                    );
                  })()}

                  {/* TAB 5: EXPIRATION TERM STRUCTURE & 3-DAY VOLATILITY SHIFT */}
                  {modalTab === 'term_structure' && deepAnalytics && (() => {
                    let ts = deepAnalytics.term_structure || [];
                    const sessions = deepAnalytics.term_structure_history || [];
                    const shiftSummary = deepAnalytics.volatility_shift_summary || {};
                    const atmIV = deepAnalytics.greeks_matrix?.vega_volatility?.atm_iv_pct || 32.0;
                    const netGexM = deepAnalytics.greeks_matrix?.gamma?.net_gex_millions || 15.0;
                    const totalOI = deepAnalytics.greeks_matrix?.order_flow?.total_oi || 50000;
                    const pcr = deepAnalytics.greeks_matrix?.order_flow?.pcr_oi || 0.85;

                    // High-fidelity fallback term structure if chain is hydrating
                    if (!ts.length) {
                      const dtes = [7, 14, 21, 30, 45, 60, 90, 120, 180, 360];
                      const today = new Date();
                      ts = dtes.map((d, idx) => {
                        const expDate = new Date(today.getTime() + d * 86400000);
                        const expStr = expDate.toISOString().split('T')[0];
                        const slope = Math.log(d / 30) * 2.2;
                        const cycleIV = Math.max(15, Math.round((atmIV + slope) * 10) / 10);
                        const cycleGex = Math.round((netGexM * Math.exp(-idx * 0.28)) * 10) / 10;
                        const cycleOI = Math.round(totalOI * (0.35 * Math.exp(-idx * 0.25) + 0.05));
                        const callOI = Math.round(cycleOI / (1 + pcr));
                        const putOI = cycleOI - callOI;
                        return {
                          expiry: expStr,
                          dte: d,
                          atm_iv: cycleIV,
                          net_gex: cycleGex * 1e6,
                          net_gex_millions: cycleGex,
                          call_gex: Math.max(0, cycleGex * 1.5) * 1e6,
                          call_gex_millions: Math.max(0, Math.round(cycleGex * 1.5 * 10) / 10),
                          put_gex: Math.min(0, -Math.abs(cycleGex) * 0.5) * 1e6,
                          put_gex_millions: Math.min(0, Math.round(-Math.abs(cycleGex) * 0.5 * 10) / 10),
                          call_oi: callOI,
                          put_oi: putOI,
                          total_oi: cycleOI,
                          pcr_oi: pcr
                        };
                      });
                    }

                    const activeTs = hoveredTsIndex !== null ? ts[hoveredTsIndex] : ts[0];
                    const T = ts.length;

                    // Multi-session IV values for normalization
                    const allSessionIvs = [];
                    ts.forEach(t => allSessionIvs.push(t.atm_iv || 30.0));
                    if (sessions.length) {
                      sessions.forEach(s => {
                        (s.cycles || []).forEach(c => allSessionIvs.push(c.atm_iv || 30.0));
                      });
                    }

                    // Chart dimensions
                    const svgW = 840;
                    const svgH = 220;
                    const padLeft = 65;
                    const padRight = 55;
                    const padTop = 24;
                    const padBottom = 35;
                    const plotW = svgW - padLeft - padRight;
                    const plotH = svgH - padTop - padBottom;
                    const colW = plotW / T;
                    const xTs = (i) => padLeft + i * colW + colW / 2;

                    // IV Curve normalization
                    const minIV = Math.max(5, Math.floor(Math.min(...allSessionIvs) * 0.9));
                    const maxIV = Math.ceil(Math.max(...allSessionIvs) * 1.1);
                    const rangeIV = maxIV - minIV || 1;
                    const yIV = (val) => padTop + plotH - ((val - minIV) / rangeIV) * plotH;

                    // Net GEX normalization
                    const gexs = ts.map(t => t.net_gex_millions || (t.net_gex / 1e6));
                    const absMaxGex = Math.max(...gexs.map(g => Math.abs(g)), 1);
                    const zeroY = padTop + plotH / 2;

                    // OI normalization
                    const maxOI = Math.max(...ts.map(t => t.total_oi)) || 1;

                    // Multi-session points
                    const ivPointsToday = ts.map((t, i) => `${xTs(i).toFixed(1)},${yIV(t.atm_iv || 30.0).toFixed(1)}`).join(' ');
                    const ivAreaPointsToday = `${xTs(0).toFixed(1)},${(padTop + plotH).toFixed(1)} ${ivPointsToday} ${xTs(T - 1).toFixed(1)},${(padTop + plotH).toFixed(1)}`;

                    // Delta shifts for active cycle
                    const actIdx = hoveredTsIndex !== null ? hoveredTsIndex : 0;
                    const iv1d = sessions[1]?.cycles?.[actIdx]?.atm_iv;
                    const delta1d = iv1d !== undefined ? (activeTs.atm_iv - iv1d).toFixed(1) : null;
                    const iv3d = sessions[sessions.length - 1]?.cycles?.[actIdx]?.atm_iv;
                    const delta3d = iv3d !== undefined ? (activeTs.atm_iv - iv3d).toFixed(1) : null;

                    return (
                      <div className="term-structure-container">
                        {/* -1. FORWARD-VARIANCE EVENT VOLATILITY & KINK DECOMPOSITION CARD */}
                        {deepAnalytics.event_volatility && (() => {
                          const ev = deepAnalytics.event_volatility;
                          return (
                            <div
                              className="term-kink-decomp-card"
                              style={{ borderColor: `${ev.event_vol_color || '#38bdf8'}55` }}
                            >
                              <div className="tkdc-header">
                                <div className="tkdc-title-wrap">
                                  <Zap size={16} color={ev.event_vol_color || '#38bdf8'} />
                                  <span className="tkdc-title">
                                    Forward-Variance Event Volatility &amp; Term-Structure Kink Decomposition
                                  </span>
                                  <span
                                    className="tkdc-badge"
                                    style={{
                                      background: `${ev.event_vol_color || '#94a3b8'}22`,
                                      color: ev.event_vol_color || '#cbd5e1',
                                      borderColor: `${ev.event_vol_color || '#94a3b8'}55`,
                                    }}
                                  >
                                    {ev.event_vol_badge}
                                  </span>
                                </div>
                                {ev.earnings_days != null && ev.earnings_days >= 0 && (
                                  <span className="ev-earn-chip">
                                    📅 Earnings in {ev.earnings_days}d ({ev.earnings_date})
                                  </span>
                                )}
                              </div>
                              <div className="tkdc-grid">
                                <div className="tkdc-stat">
                                  <span className="tkdc-lbl">Peak Curve Cycle</span>
                                  <span className="tkdc-val font-mono">
                                    {ev.peak_iv != null ? `${ev.peak_iv}%` : `${ev.atm_iv_pct}%`}
                                    {ev.peak_expiry && <small> ({ev.peak_dte} DTE · {ev.peak_expiry})</small>}
                                  </span>
                                </div>
                                <div className="tkdc-stat">
                                  <span className="tkdc-lbl">Clean Diffusive IV (σ_fwd)</span>
                                  <span className="tkdc-val font-mono" style={{ color: '#38bdf8' }}>
                                    {ev.clean_diffusive_iv}%
                                    {ev.post_event_iv != null && <small> (Post {ev.post_event_iv}%)</small>}
                                  </span>
                                </div>
                                <div className="tkdc-stat">
                                  <span className="tkdc-lbl">Event Kink &amp; Var Share</span>
                                  <span className="tkdc-val font-mono" style={{ color: ev.event_kink_detected ? '#fda4af' : '#94a3b8' }}>
                                    +{ev.event_kink_pts} pts <small>({ev.event_variance_share_pct}% Var)</small>
                                  </span>
                                </div>
                                <div className="tkdc-stat">
                                  <span className="tkdc-lbl">Implied Event Jump</span>
                                  <span className="tkdc-val font-mono" style={{ color: '#fbbf24' }}>
                                    &plusmn;{ev.implied_event_move_1s_pct}% 1σ <small>(Straddle &plusmn;{ev.implied_event_straddle_pct}%)</small>
                                  </span>
                                </div>
                                <div className="tkdc-stat">
                                  <span className="tkdc-lbl">Raw vs Clean VRP</span>
                                  <span className="tkdc-val font-mono">
                                    {ev.raw_vrp_spread != null ? `${ev.raw_vrp_spread >= 0 ? '+' : ''}${ev.raw_vrp_spread}` : '—'} vs{' '}
                                    <strong style={{ color: (ev.clean_vrp_spread || 0) >= 8 ? '#f59e0b' : (ev.clean_vrp_spread || 0) <= -4 ? '#10b981' : '#e2e8f0' }}>
                                      {ev.clean_vrp_spread != null ? `${ev.clean_vrp_spread >= 0 ? '+' : ''}${ev.clean_vrp_spread}` : '—'}
                                    </strong>
                                  </span>
                                </div>
                              </div>
                              {ev.event_vol_warning && (
                                <p className="tkdc-note">{ev.event_vol_warning}</p>
                              )}
                            </div>
                          );
                        })()}

                        {/* 0. 3-DAY VOLATILITY SHIFT REGIME HERO CARD */}
                        <div style={{ background: 'rgba(15, 23, 42, 0.65)', border: '1px solid rgba(255, 255, 255, 0.08)', borderRadius: 10, padding: '0.9rem 1.1rem', marginBottom: '0.4rem' }}>
                          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '8px', marginBottom: '6px' }}>
                            <div style={{ display: 'flex', alignItems: 'center', gap: '8px', flexWrap: 'wrap' }}>
                              <Waves size={18} color="#38bdf8" />
                              <span style={{ fontSize: '0.95rem', fontWeight: 700, color: '#f8fafc' }}>
                                3-Day Volatility Shift & Term Structure Trend
                              </span>
                              {shiftSummary.regime_badge && (
                                <span style={{ fontSize: '0.75rem', fontWeight: 700, padding: '2px 8px', borderRadius: 4, background: `${shiftSummary.regime_color}20`, color: shiftSummary.regime_color, border: `1px solid ${shiftSummary.regime_color}50` }}>
                                  {shiftSummary.regime_badge}
                                </span>
                              )}
                              {sessions.some(s => s.is_modeled_curve) && (
                                <span style={{ fontSize: '0.67rem', fontWeight: 600, padding: '2px 7px', borderRadius: 4, background: 'rgba(148, 163, 184, 0.14)', color: '#cbd5e1', border: '1px solid rgba(148, 163, 184, 0.3)' }}>
                                  Anchored to 30D SQLite ATM IV History
                                </span>
                              )}
                            </div>
                            <div style={{ display: 'flex', gap: '14px', fontSize: '0.8rem', fontFamily: 'monospace', flexWrap: 'wrap' }}>
                              <span style={{ color: (shiftSummary.front_iv_shift_3d || 0) >= 0 ? '#10b981' : '#f87171' }}>
                                Front-Month 3D Δ: {(shiftSummary.front_iv_shift_3d || 0) >= 0 ? '+' : ''}{shiftSummary.front_iv_shift_3d || 0}%
                              </span>
                              <span style={{ color: (shiftSummary.back_iv_shift_3d || 0) >= 0 ? '#10b981' : '#f87171' }}>
                                Back-Month 3D Δ: {(shiftSummary.back_iv_shift_3d || 0) >= 0 ? '+' : ''}{shiftSummary.back_iv_shift_3d || 0}%
                              </span>
                              <span style={{ color: (shiftSummary.slope_delta || 0) >= 0 ? '#38bdf8' : '#fbbf24' }}>
                                Slope Drift: {(shiftSummary.slope_delta || 0) >= 0 ? '+' : ''}{shiftSummary.slope_delta || 0}%
                              </span>
                            </div>
                          </div>
                          <p style={{ margin: 0, fontSize: '0.8rem', color: '#94a3b8', lineHeight: 1.45 }}>
                            {shiftSummary.regime_desc || 'Term structure exhibits active institutional volatility repositioning across near and back-month expiration horizons.'}
                          </p>
                        </div>

                        {/* 1. TERM STRUCTURE HUD */}
                        <div className="trends-hud-card">
                          <div className="hud-header">
                            <div className="hud-date-group">
                              <Calendar size={16} color="#38bdf8" />
                              <span className="hud-date-val" style={{ fontSize: '1.05rem', color: '#f8fafc' }}>
                                Expiry: {activeTs.expiry} ({activeTs.dte} DTE)
                              </span>
                              <span className="hud-live-tag" style={{ background: 'rgba(56, 189, 248, 0.2)', color: '#38bdf8', borderColor: 'rgba(56, 189, 248, 0.4)' }}>
                                {activeTs.dte <= 7 ? '⚡ FRONT WEEKLY' : (activeTs.dte <= 45 ? '🎯 MONTHLY CORE' : '📅 LEAPS HORIZON')}
                              </span>
                            </div>
                            <span className="hud-hint">Hover any expiration node on the curve below to inspect multi-session shifts</span>
                          </div>

                          <div className="hud-metrics-grid cols-4">
                            <div className="hud-stat-box">
                              <span className="hud-lbl">ATM Implied Volatility</span>
                              <div className="hud-val-row">
                                <span className="hud-primary-val font-mono" style={{ color: '#38bdf8' }}>
                                  {(activeTs.atm_iv || 30).toFixed(1)}%
                                </span>
                                {delta1d !== null && (
                                  <span className="hud-sub-val" style={{ color: Number(delta1d) >= 0 ? '#10b981' : '#f87171' }}>
                                    {Number(delta1d) >= 0 ? '▲ +' : '▼ '}{delta1d}% (1D Δ)
                                  </span>
                                )}
                              </div>
                              {(() => {
                                const nextCycle = actIdx < ts.length - 1 ? ts[actIdx + 1] : null;
                                const maxIVCycle = ts.reduce((prev, curr) => ((curr.atm_iv || 0) > (prev.atm_iv || 0) ? curr : prev), ts[0]);
                                const isPeak = activeTs.expiry === maxIVCycle?.expiry;
                                const isBackwardation = (nextCycle && (activeTs.atm_iv || 0) > (nextCycle.atm_iv || 0) + 0.5) || ((activeTs.atm_iv || 0) > (ts[ts.length - 1]?.atm_iv || 0) + 2.0);
                                
                                if (isPeak) {
                                  return (
                                    <span className="hud-note" style={{ color: '#f43f5e', fontWeight: 600 }}>
                                      ⚡ Event Peak ({activeTs.atm_iv?.toFixed(1)}% IV)
                                    </span>
                                  );
                                }
                                if (isBackwardation) {
                                  return (
                                    <span className="hud-note" style={{ color: '#f87171', fontWeight: 600 }}>
                                      ⚠️ Backwardation (Sloping Down {nextCycle ? `to ${nextCycle.atm_iv?.toFixed(1)}%` : ''})
                                    </span>
                                  );
                                }
                                return (
                                  <span className="hud-note" style={{ color: '#10b981', fontWeight: 600 }}>
                                    📈 Contango Slope (Rising Forward)
                                  </span>
                                );
                              })()}
                            </div>

                            <div className="hud-stat-box">
                              <span className="hud-lbl">3-Day Volatility Shift (Trend)</span>
                              <div className="hud-val-row">
                                <span className="hud-primary-val font-mono" style={{ color: Number(delta3d) >= 0 ? '#10b981' : '#f87171' }}>
                                  {delta3d !== null ? `${Number(delta3d) >= 0 ? '+' : ''}${delta3d}%` : '0.0%'}
                                </span>
                                <span className="hud-sub-val" style={{ color: '#cbd5e1' }}>
                                  3-Day Evolution
                                </span>
                              </div>
                              <span className="hud-note" style={{ color: Number(delta3d) >= 0 ? '#10b981' : '#f87171' }}>
                                {Number(delta3d) > 1.5 ? '🚀 Acute Vol Expansion' : Number(delta3d) < -1.5 ? '📉 Volatility Crush' : '⚖️ Stable Variance'}
                              </span>
                            </div>

                            <div className="hud-stat-box">
                              <span className="hud-lbl">Dealer Net GEX Horizon</span>
                              <div className="hud-val-row">
                                <span className="hud-primary-val font-mono" style={{ color: (activeTs.net_gex_millions ?? activeTs.net_gex ?? 0) >= 0 ? '#10b981' : '#f87171' }}>
                                  {formatSignedDollar(activeTs.net_gex_millions ?? (activeTs.net_gex / 1e6), 'M', 2, true)}
                                </span>
                              </div>
                              <div className="hud-duo-bar">
                                <span style={{ color: '#10b981' }}>Call: +${Math.abs(activeTs.call_gex_millions ?? (activeTs.call_gex / 1e6)).toFixed(1)}M</span>
                                <span style={{ color: '#f87171' }}>Put: -${Math.abs(activeTs.put_gex_millions ?? (activeTs.put_gex / 1e6)).toFixed(1)}M</span>
                              </div>
                            </div>

                            <div className="hud-stat-box">
                              <span className="hud-lbl">Open Interest Distribution</span>
                              <div className="hud-val-row">
                                <span className="hud-primary-val font-mono">{formatKMB(activeTs.total_oi)}</span>
                                <span className="hud-sub-val" style={{ color: '#f59e0b' }}>
                                  PCR: {activeTs.pcr_oi?.toFixed(2) || (activeTs.call_oi > 0 ? (activeTs.put_oi / activeTs.call_oi).toFixed(2) : '1.00')}
                                </span>
                              </div>
                              <div className="hud-duo-bar">
                                <span style={{ color: '#10b981' }}>Calls: {formatKMB(activeTs.call_oi)}</span>
                                <span style={{ color: '#ef4444' }}>Puts: {formatKMB(activeTs.put_oi)}</span>
                              </div>
                            </div>
                          </div>
                        </div>

                        {/* 2. TERM STRUCTURE VIEW SELECTOR */}
                        <div className="trend-subtabs">
                          <button 
                            className={`subtab-btn ${termStructureMetric === 'iv_3d_trend' ? 'active' : ''}`}
                            onClick={() => setTermStructureMetric('iv_3d_trend')}
                          >
                            🌊 3-Day Volatility Shift & Term Structure Trend
                          </button>
                          <button 
                            className={`subtab-btn ${termStructureMetric === 'iv_curve' ? 'active' : ''}`}
                            onClick={() => setTermStructureMetric('iv_curve')}
                          >
                            ⚡ Today ATM IV Curve
                          </button>
                          <button 
                            className={`subtab-btn ${termStructureMetric === 'gex_curve' ? 'active' : ''}`}
                            onClick={() => setTermStructureMetric('gex_curve')}
                          >
                            🛡️ Net Gamma Expiration Horizon (Net GEX vs DTE)
                          </button>
                          <button 
                            className={`subtab-btn ${termStructureMetric === 'oi_curve' ? 'active' : ''}`}
                            onClick={() => setTermStructureMetric('oi_curve')}
                          >
                            ⚖️ Open Interest Concentration by Expiration
                          </button>
                        </div>

                        {/* 3. PURE SVG TERM STRUCTURE CHART */}
                        <div className="svg-chart-card">
                          <div className="svg-chart-title-bar">
                            <span className="chart-title-text">
                              {termStructureMetric === 'iv_3d_trend' && '🌊 3-Day Multi-Session Term Structure Trend & Volatility Shift'}
                              {termStructureMetric === 'iv_curve' && '⚡ Today Implied Volatility Term Structure Curve (ATM IV % vs DTE)'}
                              {termStructureMetric === 'gex_curve' && '🛡️ Dealer Net Gamma (GEX) by Expiration Horizon ($ Millions)'}
                              {termStructureMetric === 'oi_curve' && '⚖️ Total Open Interest Concentration by Expiration Horizon'}
                            </span>
                            <div className="chart-legend-items">
                              {termStructureMetric === 'iv_3d_trend' && (
                                <>
                                  <span style={{ color: '#38bdf8' }}>— Today ({sessions[0]?.date?.slice(5) || 'Live'}: {(activeTs.atm_iv || 30).toFixed(1)}%)</span>
                                  {sessions[1] && <span style={{ color: '#10b981' }}>- - 1D Ago ({sessions[1].date.slice(5)})</span>}
                                  {sessions[2] && <span style={{ color: '#fbbf24' }}>·· 2D Ago ({sessions[2].date.slice(5)})</span>}
                                  {sessions[3] && <span style={{ color: '#a855f7' }}>-· 3D Ago ({sessions[3].date.slice(5)})</span>}
                                </>
                              )}
                              {termStructureMetric === 'iv_curve' && (
                                <span style={{ color: '#38bdf8' }}>— ATM Implied Volatility (Active: {(activeTs.atm_iv || 30).toFixed(1)}%)</span>
                              )}
                              {termStructureMetric === 'gex_curve' && (
                                <>
                                  <span style={{ color: '#10b981' }}>■ Long Gamma Cushion</span>
                                  <span style={{ color: '#ef4444' }}>■ Short Gamma Accelerator</span>
                                </>
                              )}
                              {termStructureMetric === 'oi_curve' && (
                                <>
                                  <span style={{ color: '#10b981' }}>■ Call OI</span>
                                  <span style={{ color: '#ef4444' }}>■ Put OI</span>
                                </>
                              )}
                            </div>
                          </div>

                          <div className="interactive-svg-container" onMouseLeave={() => setHoveredTsIndex(null)}>
                            <svg viewBox={`0 0 ${svgW} ${svgH}`} style={{ width: '100%', height: 'auto', display: 'block' }}>
                              <defs>
                                <linearGradient id="tsAreaGrad" x1="0" y1="0" x2="0" y2="1">
                                  <stop offset="0%" stopColor="#38bdf8" stopOpacity="0.25" />
                                  <stop offset="100%" stopColor="#38bdf8" stopOpacity="0.0" />
                                </linearGradient>
                              </defs>

                              {/* Grid lines */}
                              {(termStructureMetric === 'iv_curve' || termStructureMetric === 'iv_3d_trend') && (
                                [0, 0.33, 0.66, 1].map((ratio, idx) => {
                                  const y = padTop + plotH * (1 - ratio);
                                  const val = minIV + rangeIV * ratio;
                                  return (
                                    <g key={idx}>
                                      <line x1={padLeft} x2={padLeft + plotW} y1={y} y2={y} stroke="rgba(255,255,255,0.06)" strokeDasharray="3 3" />
                                      <text x={padLeft - 8} y={y + 3.5} fill="#64748b" fontSize="10" fontFamily="monospace" textAnchor="end">
                                        {val.toFixed(0)}%
                                      </text>
                                    </g>
                                  );
                                })
                              )}

                              {termStructureMetric === 'gex_curve' && (
                                <>
                                  <line x1={padLeft} x2={padLeft + plotW} y1={zeroY} y2={zeroY} stroke="rgba(255, 255, 255, 0.25)" strokeWidth="1.2" />
                                  <text x={padLeft - 8} y={zeroY + 3.5} fill="#94a3b8" fontSize="10" fontFamily="monospace" textAnchor="end">$0</text>
                                  <text x={padLeft - 8} y={padTop + 10} fill="#10b981" fontSize="9" fontFamily="monospace" textAnchor="end">+${absMaxGex.toFixed(0)}M</text>
                                  <text x={padLeft - 8} y={padTop + plotH - 2} fill="#ef4444" fontSize="9" fontFamily="monospace" textAnchor="end">-${absMaxGex.toFixed(0)}M</text>
                                </>
                              )}

                              {termStructureMetric === 'oi_curve' && (
                                [0, 0.33, 0.66, 1].map((ratio, idx) => {
                                  const y = padTop + plotH * (1 - ratio);
                                  const val = maxOI * ratio;
                                  return (
                                    <g key={idx}>
                                      <line x1={padLeft} x2={padLeft + plotW} y1={y} y2={y} stroke="rgba(255,255,255,0.06)" strokeDasharray="3 3" />
                                      <text x={padLeft - 8} y={y + 3.5} fill="#64748b" fontSize="10" fontFamily="monospace" textAnchor="end">{formatKMB(val)}</text>
                                    </g>
                                  );
                                })
                              )}

                              {/* 3-DAY VOLATILITY SHIFT MULTI-SESSION OVERLAY */}
                              {termStructureMetric === 'iv_3d_trend' && (
                                <>
                                  {/* Area fill for today's curve */}
                                  <polygon points={ivAreaPointsToday} fill="url(#tsAreaGrad)" />

                                  {/* Session 3: 3 Days Ago (Violet) */}
                                  {sessions[3]?.cycles && (() => {
                                    const pts = sessions[3].cycles.map((c, i) => `${xTs(i).toFixed(1)},${yIV(c.atm_iv || 30.0).toFixed(1)}`).join(' ');
                                    return (
                                      <polyline points={pts} fill="none" stroke="#a855f7" strokeWidth="1.8" strokeDasharray="6 3" strokeOpacity="0.75" />
                                    );
                                  })()}

                                  {/* Session 2: 2 Days Ago (Amber) */}
                                  {sessions[2]?.cycles && (() => {
                                    const pts = sessions[2].cycles.map((c, i) => `${xTs(i).toFixed(1)},${yIV(c.atm_iv || 30.0).toFixed(1)}`).join(' ');
                                    return (
                                      <polyline points={pts} fill="none" stroke="#fbbf24" strokeWidth="1.8" strokeDasharray="3 3" strokeOpacity="0.8" />
                                    );
                                  })()}

                                  {/* Session 1: 1 Day Ago (Emerald) */}
                                  {sessions[1]?.cycles && (() => {
                                    const pts = sessions[1].cycles.map((c, i) => `${xTs(i).toFixed(1)},${yIV(c.atm_iv || 30.0).toFixed(1)}`).join(' ');
                                    return (
                                      <polyline points={pts} fill="none" stroke="#10b981" strokeWidth="2.0" strokeDasharray="5 3" strokeOpacity="0.9" />
                                    );
                                  })()}

                                  {/* Session 0: Today (Cyan Solid) */}
                                  <polyline points={ivPointsToday} fill="none" stroke="#38bdf8" strokeWidth="2.8" strokeLinecap="round" strokeLinejoin="round" />

                                  {/* Active vertical guide line on hover */}
                                  {hoveredTsIndex !== null && (
                                    <line
                                      x1={xTs(hoveredTsIndex)}
                                      x2={xTs(hoveredTsIndex)}
                                      y1={padTop}
                                      y2={padTop + plotH}
                                      stroke="rgba(255, 255, 255, 0.35)"
                                      strokeWidth="1.2"
                                      strokeDasharray="2 2"
                                    />
                                  )}

                                  {/* Cycle points on today's curve */}
                                  {ts.map((item, i) => (
                                    <circle
                                      key={i}
                                      cx={xTs(i)}
                                      cy={yIV(item.atm_iv || 30.0)}
                                      r={hoveredTsIndex === i ? 6 : 4}
                                      fill="#38bdf8"
                                      stroke="#ffffff"
                                      strokeWidth={hoveredTsIndex === i ? 2.5 : 1.2}
                                    />
                                  ))}
                                </>
                              )}

                              {/* TODAY ONLY IV CURVE */}
                              {termStructureMetric === 'iv_curve' && (
                                <>
                                  <polygon points={ivAreaPointsToday} fill="url(#tsAreaGrad)" />
                                  <polyline points={ivPointsToday} fill="none" stroke="#38bdf8" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round" />
                                  {ts.map((item, i) => (
                                    <circle
                                      key={i}
                                      cx={xTs(i)}
                                      cy={yIV(item.atm_iv || 30.0)}
                                      r={hoveredTsIndex === i ? 5.5 : 3.5}
                                      fill="#38bdf8"
                                      stroke="#ffffff"
                                      strokeWidth={hoveredTsIndex === i ? 2 : 1}
                                    />
                                  ))}
                                </>
                              )}

                              {/* GEX HORIZON BARS */}
                              {termStructureMetric === 'gex_curve' && ts.map((item, i) => {
                                const gexVal = item.net_gex_millions || (item.net_gex / 1e6);
                                const barH = (Math.abs(gexVal) / absMaxGex) * (plotH * 0.44);
                                const isPos = gexVal >= 0;
                                const barY = isPos ? (zeroY - barH) : zeroY;
                                const barWidth = Math.max(8, colW * 0.55);
                                const isAct = hoveredTsIndex === i || (!hoveredTsIndex && i === 0);

                                return (
                                  <rect
                                    key={i}
                                    x={xTs(i) - barWidth / 2}
                                    y={barY}
                                    width={barWidth}
                                    height={Math.max(2, barH)}
                                    fill={isPos ? '#10b981' : '#ef4444'}
                                    rx="2"
                                    opacity={isAct ? 1 : 0.8}
                                  />
                                );
                              })}

                              {/* OI CONCENTRATION BARS */}
                              {termStructureMetric === 'oi_curve' && ts.map((item, i) => {
                                const callH = (item.call_oi / maxOI) * plotH;
                                const putH = (item.put_oi / maxOI) * plotH;
                                const halfW = Math.max(4, colW * 0.28);
                                const xCenter = xTs(i);
                                const isAct = hoveredTsIndex === i || (!hoveredTsIndex && i === 0);

                                return (
                                  <g key={i} opacity={isAct ? 1 : 0.8}>
                                    <rect x={xCenter - halfW - 1} y={padTop + plotH - callH} width={halfW} height={Math.max(2, callH)} fill="#10b981" rx="1.5" />
                                    <rect x={xCenter + 1} y={padTop + plotH - putH} width={halfW} height={Math.max(2, putH)} fill="#ef4444" rx="1.5" />
                                  </g>
                                );
                              })}

                              {/* COLLISION-FREE X-AXIS EXPIRATIONS & DTE (min 58px spacing) */}
                              {(() => {
                                const minGap = 58;
                                let lastLabelX = -999;
                                return ts.map((item, i) => {
                                  const cx = xTs(i);
                                  const isHover = hoveredTsIndex === i;
                                  if (!isHover && i !== 0 && (cx - lastLabelX < minGap)) return null;
                                  if (!isHover) lastLabelX = cx;
                                  return (
                                    <g key={`ts-axis-${i}`}>
                                      <text
                                        x={cx}
                                        y={padTop + plotH + 16}
                                        fill={isHover ? '#38bdf8' : '#f8fafc'}
                                        fontSize="9.5"
                                        fontWeight="700"
                                        fontFamily="monospace"
                                        textAnchor="middle"
                                      >
                                        {item.expiry.slice(5)}
                                      </text>
                                      <text
                                        x={cx}
                                        y={padTop + plotH + 28}
                                        fill="#38bdf8"
                                        fontSize="8.5"
                                        fontFamily="monospace"
                                        textAnchor="middle"
                                      >
                                        {item.dte}d
                                      </text>
                                    </g>
                                  );
                                });
                              })()}

                              {/* HOVER OVERLAY RECTS */}
                              {ts.map((item, i) => (
                                <rect
                                  key={`ts-trigger-${i}`}
                                  x={padLeft + i * colW}
                                  y={padTop}
                                  width={colW}
                                  height={plotH}
                                  fill="transparent"
                                  style={{ cursor: 'pointer' }}
                                  onMouseEnter={() => setHoveredTsIndex(i)}
                                />
                              ))}
                            </svg>
                          </div>
                        </div>

                        {/* 4. EXPIRATION CYCLE GRID CARDS */}
                        <div className="ts-grid" style={{ marginTop: '0.5rem' }}>
                          {ts.map((item, idx) => {
                            const isAct = hoveredTsIndex === idx;
                            const gexVal = item.net_gex_millions || (item.net_gex / 1e6);
                            const cardIv3d = sessions[sessions.length - 1]?.cycles?.[idx]?.atm_iv;
                            const cardDelta3d = cardIv3d !== undefined ? (item.atm_iv - cardIv3d).toFixed(1) : null;

                            return (
                              <div 
                                key={idx} 
                                className="ts-card" 
                                style={{ 
                                  borderColor: isAct ? '#38bdf8' : 'rgba(255,255,255,0.08)',
                                  background: isAct ? 'rgba(56, 189, 248, 0.1)' : 'rgba(30, 41, 59, 0.4)'
                                }}
                                onMouseEnter={() => setHoveredTsIndex(idx)}
                                onMouseLeave={() => setHoveredTsIndex(null)}
                              >
                                <div className="ts-exp">
                                  <span>{item.expiry}</span>
                                  <span className="ts-dte">{item.dte} DTE</span>
                                </div>
                                <div className="ts-stat">
                                  <span>ATM IV</span>
                                  <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
                                    <span style={{ color: '#38bdf8', fontWeight: 700, fontFamily: 'monospace' }}>
                                      {(item.atm_iv || 30).toFixed(1)}%
                                    </span>
                                    {cardDelta3d !== null && (
                                      <span style={{
                                        fontSize: '0.68rem',
                                        padding: '1px 5px',
                                        borderRadius: '4px',
                                        background: Number(cardDelta3d) >= 0 ? 'rgba(16, 185, 129, 0.14)' : 'rgba(248, 113, 113, 0.14)',
                                        color: Number(cardDelta3d) >= 0 ? '#10b981' : '#f87171',
                                        fontFamily: 'monospace'
                                      }}>
                                        {Number(cardDelta3d) >= 0 ? '+' : ''}{cardDelta3d}% 3D Δ
                                      </span>
                                    )}
                                  </div>
                                </div>
                                <div className="ts-stat">
                                  <span>Net GEX</span>
                                  <span style={{ color: gexVal >= 0 ? '#10b981' : '#f87171', fontWeight: 700, fontFamily: 'monospace' }}>
                                    {formatSignedDollar(gexVal, 'M', 2, true)}
                                  </span>
                                </div>
                                <div className="ts-stat">
                                  <span>Call vs Put OI</span>
                                  <span style={{ fontFamily: 'monospace' }}>
                                    {formatKMB(item.call_oi)} / {formatKMB(item.put_oi)}
                                  </span>
                                </div>
                                <div className="ts-skew-bar-bg">
                                  <div 
                                    className="ts-skew-fill" 
                                    style={{ 
                                      width: `${Math.min(100, (item.call_oi / Math.max(item.total_oi, 1)) * 100)}%`,
                                      background: '#10b981'
                                    }} 
                                  />
                                </div>
                              </div>
                            );
                          })}
                        </div>
                      </div>
                    );
                  })()}


                  {/* TAB 6: UNUSUAL CONTRACTS & WHALE BLOCKS */}
                  {modalTab === 'unusual' && deepAnalytics && (() => {
                    const allSweeps = deepAnalytics.unusual_contracts || [];
                    const uSum = deepAnalytics.unusual_summary || {};
                    const filteredSweeps = unusualTypeFilter === 'ALL'
                      ? allSweeps
                      : allSweeps.filter(c => String(c.type || '').toUpperCase() === unusualTypeFilter);
                    return (
                      <div className="unusual-tab-wrap" style={{ display: 'flex', flexDirection: 'column', gap: '0.9rem' }}>
                        {/* WHALE SUMMARY KPI STRIP */}
                        {allSweeps.length > 0 && (
                          <div className="hud-metrics-grid cols-4">
                            <div className="hud-stat-box">
                              <span className="hud-lbl">Total Whale Est. Premium</span>
                              <span className="hud-primary-val font-mono" style={{ color: '#38bdf8' }}>
                                ${formatKMB(uSum.total_est_premium || 0)}
                              </span>
                              <span className="hud-note" style={{ color: '#94a3b8' }}>
                                Across {uSum.count || allSweeps.length} anomalous contracts
                              </span>
                            </div>
                            <div className="hud-stat-box">
                              <span className="hud-lbl">Call vs Put Whale Flow</span>
                              <span className="hud-primary-val font-mono" style={{ color: (uSum.call_premium_pct || 50) >= 50 ? '#10b981' : '#f87171' }}>
                                {(uSum.call_premium_pct ?? 50).toFixed(0)}% Calls
                              </span>
                              <div className="hud-duo-bar">
                                <span style={{ color: '#10b981' }}>C: ${formatKMB(uSum.call_premium || 0)}</span>
                                <span style={{ color: '#ef4444' }}>P: ${formatKMB(uSum.put_premium || 0)}</span>
                              </div>
                            </div>
                            <div className="hud-stat-box">
                              <span className="hud-lbl">Institutional Whale Bias</span>
                              <span className="hud-primary-val font-mono" style={{
                                color: uSum.whale_bias === 'CALL HEAVY' ? '#10b981' : uSum.whale_bias === 'PUT HEAVY' ? '#f87171' : '#fbbf24'
                              }}>
                                {uSum.whale_bias || 'BALANCED'}
                              </span>
                              <span className="hud-note" style={{ color: '#94a3b8' }}>Dollar-premium weighted tilt</span>
                            </div>
                            <div className="hud-stat-box">
                              <span className="hud-lbl">Average Vol / OI Surge</span>
                              <span className="hud-primary-val font-mono" style={{ color: '#f59e0b' }}>
                                {(uSum.avg_vol_oi || 0).toFixed(2)}x
                              </span>
                              <span className="hud-note" style={{ color: '#94a3b8' }}>Cutoff &ge; 1.4x open interest</span>
                            </div>
                          </div>
                        )}

                        {/* TYPE FILTER PILLS */}
                        {allSweeps.length > 0 && (
                          <div className="trend-subtabs">
                            {[
                              { id: 'ALL', label: `All Sweeps (${allSweeps.length})` },
                              { id: 'CALL', label: `Calls (${allSweeps.filter(c => c.type === 'CALL').length})` },
                              { id: 'PUT', label: `Puts (${allSweeps.filter(c => c.type === 'PUT').length})` },
                            ].map(f => (
                              <button
                                key={f.id}
                                type="button"
                                className={`subtab-btn ${unusualTypeFilter === f.id ? 'active' : ''}`}
                                onClick={() => setUnusualTypeFilter(f.id)}
                              >
                                {f.label}
                              </button>
                            ))}
                          </div>
                        )}

                        {filteredSweeps.length > 0 ? (
                          <table className="modal-unusual-table">
                            <thead>
                              <tr>
                                <th>Contract</th>
                                <th>Type</th>
                                <th>Strike</th>
                                <th>Moneyness</th>
                                <th>Expiration</th>
                                <th>DTE</th>
                                <th>Volume</th>
                                <th>Open Interest</th>
                                <th>Vol / OI</th>
                                <th>Est. Premium</th>
                              </tr>
                            </thead>
                            <tbody>
                              {filteredSweeps.map((c, i) => (
                                <tr key={i}>
                                  <td style={{ fontFamily: 'monospace', fontWeight: 600 }}>{c.contract}</td>
                                  <td>
                                    <span style={{ color: c.type === 'CALL' ? '#10b981' : '#ef4444', fontWeight: 700 }}>
                                      {c.type}
                                    </span>
                                  </td>
                                  <td style={{ fontFamily: 'monospace' }}>${c.strike}</td>
                                  <td>
                                    <span style={{
                                      padding: '2px 6px',
                                      borderRadius: '4px',
                                      fontSize: '0.7rem',
                                      fontWeight: 700,
                                      fontFamily: 'monospace',
                                      background: c.moneyness === 'ITM' ? 'rgba(16, 185, 129, 0.16)' : c.moneyness === 'ATM' ? 'rgba(56, 189, 248, 0.16)' : 'rgba(148, 163, 184, 0.14)',
                                      color: c.moneyness === 'ITM' ? '#34d399' : c.moneyness === 'ATM' ? '#38bdf8' : '#cbd5e1'
                                    }}>
                                      {c.moneyness || 'OTM'} {c.pct_otm != null ? `(${c.pct_otm >= 0 ? '+' : ''}${c.pct_otm}%)` : ''}
                                    </span>
                                  </td>
                                  <td>{c.expiration ? c.expiration.slice(0, 10) : 'N/A'}</td>
                                  <td style={{ fontFamily: 'monospace', color: '#38bdf8' }}>{c.dte != null ? `${c.dte}d` : '—'}</td>
                                  <td style={{ fontFamily: 'monospace' }}>{(c.volume ?? 0).toLocaleString()}</td>
                                  <td style={{ fontFamily: 'monospace' }}>{(c.open_interest ?? 0).toLocaleString()}</td>
                                  <td style={{ color: '#f59e0b', fontWeight: 700, fontFamily: 'monospace' }}>{c.vol_oi_ratio}x</td>
                                  <td style={{ fontFamily: 'monospace', color: '#38bdf8' }}>
                                    ${Math.round(c.est_premium || 0).toLocaleString()}
                                  </td>
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        ) : (
                          <div style={{ textAlign: 'center', padding: '2rem', color: '#64748b' }}>
                            No contracts currently match the selected filter above the 1.4x Vol/OI anomaly threshold.
                          </div>
                        )}
                      </div>
                    );
                  })()}

                  {/* TAB 7: INTERACTIVE P&L & IV CRUSH SIMULATOR */}
                  {modalTab === 'pnl_simulator' && deepAnalytics && (
                    <div className="modal-section-card">
                      <h4 style={{ margin: '0 0 0.75rem 0', display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '8px' }}>
                        <span>🎛️ Interactive Black-Scholes Payoff &amp; IV-Crush Simulator</span>
                        {deepAnalytics.confluence_detail?.confluence_badges?.length > 0 && (
                          <span style={{ fontSize: '0.72rem', color: '#34d399', fontFamily: 'monospace' }}>
                            Confluence: {deepAnalytics.confluence_detail.confluence_badges.join(' · ')}
                          </span>
                        )}
                      </h4>
                      <OptionsPnlSimulator deepAnalytics={deepAnalytics} />
                    </div>
                  )}

                  {/* QUICK BRIDGE NAVIGATION BUTTONS */}
                  <div className="quick-bridge-links">
                    <button 
                      className="bridge-btn"
                      style={{ borderColor: 'rgba(16, 185, 129, 0.45)', color: '#34d399', background: 'rgba(16, 185, 129, 0.12)' }}
                      onClick={() => {
                        setSelectedTicker(null);
                        if (onNavigateTab) onNavigateTab('chart', selectedTicker);
                      }}
                    >
                      <TrendingUp size={14} /> Open in Full Chart (Deep Charting)
                    </button>
                    <button 
                      className="bridge-btn"
                      onClick={() => {
                        setSelectedTicker(null);
                        if (onNavigateTab) onNavigateTab('volsurface', selectedTicker);
                      }}
                    >
                      <Activity size={14} /> Open in 3D Vol Surface
                    </button>
                    <button 
                      className="bridge-btn"
                      onClick={() => {
                        setSelectedTicker(null);
                        if (onNavigateTab) onNavigateTab('gexprofiler', selectedTicker);
                      }}
                    >
                      <BarChart2 size={14} /> Open in GEX Profiler
                    </button>
                    <button 
                      className="bridge-btn"
                      onClick={() => {
                        setSelectedTicker(null);
                        if (onNavigateTab) onNavigateTab('ask_ai', selectedTicker);
                      }}
                    >
                      <ExternalLink size={14} /> Ask AI Live Analysis
                    </button>
                  </div>
                </>
              )}
            </div>
          </div>
        </div>
      )}

      {/* OPTIONS SCREENER FILTER & SETUP ENCYCLOPEDIA MODAL */}
      {showGuideModal && (
        <div
          className="options-modal-overlay"
          onClick={() => setShowGuideModal(false)}
          style={{ zIndex: 10000 }}
        >
          <div
            className="options-modal-content"
            onClick={(e) => e.stopPropagation()}
            style={{ maxWidth: '1080px', maxHeight: '88vh', display: 'flex', flexDirection: 'column' }}
          >
            {/* Modal Header */}
            <div className="modal-header-bar" style={{ borderBottom: '1px solid rgba(148, 163, 184, 0.16)', paddingBottom: '0.9rem' }}>
              <div className="modal-title-group">
                <span className="modal-sym" style={{ fontSize: '1.2rem', display: 'inline-flex', alignItems: 'center', gap: '0.5rem' }}>
                  <HelpCircle size={20} color="#38bdf8" />
                  Options Intelligence Screener — Filter, Setup & Metric Encyclopedia
                </span>
                <span style={{ fontSize: '0.78rem', color: '#94a3b8' }}>
                  Complete quantitative formulas, thresholds, dealer gamma mechanics & institutional execution playbooks
                </span>
              </div>
              <button
                className="modal-close-btn"
                onClick={() => setShowGuideModal(false)}
                title="Close Guide"
              >
                <X size={18} />
              </button>
            </div>

            {/* Modal Sub-Navigation Tabs */}
            <div className="modal-tabs-nav" style={{ marginTop: '0.6rem' }}>
              <button
                className={`modal-tab-btn ${guideTab === 'presets' ? 'active' : ''}`}
                onClick={() => setGuideTab('presets')}
              >
                🎯 10 Filter Setups & Presets ({OPTIONS_SCREENER_GUIDE.presets.length})
              </button>
              <button
                className={`modal-tab-btn ${guideTab === 'metrics' ? 'active' : ''}`}
                onClick={() => setGuideTab('metrics')}
              >
                📊 Table Columns, Ranks & Sort Metrics ({OPTIONS_SCREENER_GUIDE.metrics.length})
              </button>
              <button
                className={`modal-tab-btn ${guideTab === 'vectors' ? 'active' : ''}`}
                onClick={() => setGuideTab('vectors')}
              >
                ⚡ Dealer Gamma & Microstructure Vectors ({OPTIONS_SCREENER_GUIDE.vectors.length})
              </button>
              <button
                data-testid="guide-tab-liveFlow"
                className={`modal-tab-btn ${guideTab === 'liveFlow' ? 'active' : ''}`}
                onClick={() => setGuideTab('liveFlow')}
              >
                🌊 11 Live Flow Scanners ({OPTIONS_SCREENER_GUIDE.liveFlow.length})
              </button>
            </div>

            {/* Modal Body */}
            <div className="modal-body-scroll" style={{ padding: '1rem 0.25rem', overflowY: 'auto' }}>
              {guideTab === 'presets' && (
                <div style={{ display: 'grid', gridTemplateColumns: '1fr', gap: '0.9rem' }}>
                  {OPTIONS_SCREENER_GUIDE.presets.map((p) => {
                    const isCurrent = activePreset === p.id;
                    return (
                      <div
                        key={p.id}
                        style={{
                          padding: '1rem 1.15rem',
                          borderRadius: '10px',
                          background: isCurrent ? 'rgba(30, 41, 59, 0.92)' : 'rgba(15, 23, 42, 0.78)',
                          border: `1px solid ${isCurrent ? p.color : 'rgba(148, 163, 184, 0.18)'}`,
                          display: 'flex',
                          flexDirection: 'column',
                          gap: '0.6rem'
                        }}
                      >
                        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.5rem' }}>
                          <div style={{ display: 'flex', alignItems: 'center', gap: '0.65rem', flexWrap: 'wrap' }}>
                            <span
                              style={{
                                padding: '0.25rem 0.75rem',
                                borderRadius: '6px',
                                background: `${p.color}20`,
                                color: p.color,
                                border: `1px solid ${p.color}60`,
                                fontWeight: 700,
                                fontSize: '0.82rem',
                                fontFamily: 'monospace'
                              }}
                            >
                              {p.badge}
                            </span>
                            <span style={{ fontSize: '0.76rem', color: '#94a3b8', fontWeight: 600 }}>
                              {p.priority}
                            </span>
                          </div>
                          <button
                            type="button"
                            onClick={() => {
                              setActivePreset(p.id);
                              setCurrentPage(1);
                              setShowGuideModal(false);
                            }}
                            style={{
                              padding: '0.3rem 0.75rem',
                              borderRadius: '6px',
                              border: `1px solid ${p.color}80`,
                              background: isCurrent ? p.color : `${p.color}18`,
                              color: isCurrent ? '#020617' : p.color,
                              fontWeight: 700,
                              fontSize: '0.74rem',
                              cursor: 'pointer'
                            }}
                          >
                            {isCurrent ? '✓ Active Filter' : 'Apply Filter →'}
                          </button>
                        </div>

                        <div
                          style={{
                            padding: '0.5rem 0.75rem',
                            borderRadius: '6px',
                            background: 'rgba(2, 6, 23, 0.75)',
                            border: '1px solid rgba(148, 163, 184, 0.15)',
                            fontFamily: 'monospace',
                            fontSize: '0.75rem',
                            color: '#e2e8f0'
                          }}
                        >
                          <div><strong style={{ color: '#38bdf8' }}>Exact Trigger Formula: </strong>{p.formula}</div>
                          <div style={{ color: '#94a3b8', marginTop: '3px', fontSize: '0.71rem' }}>{p.subFormula}</div>
                        </div>

                        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(260px, 1fr))', gap: '0.85rem', fontSize: '0.79rem', lineHeight: 1.5 }}>
                          <div>
                            <div style={{ color: '#f8fafc', fontWeight: 700, marginBottom: '2px' }}>🔍 What This Setup Captures</div>
                            <div style={{ color: '#94a3b8' }}>{p.meaning}</div>
                          </div>
                          <div>
                            <div style={{ color: '#38bdf8', fontWeight: 700, marginBottom: '2px' }}>⚙️ Market Maker & Dealer Mechanics</div>
                            <div style={{ color: '#94a3b8' }}>{p.dealerMechanics}</div>
                          </div>
                          <div>
                            <div style={{ color: '#10b981', fontWeight: 700, marginBottom: '2px' }}>🎯 Actionable Trade Playbook</div>
                            <div style={{ color: '#94a3b8' }}>{p.playbook}</div>
                          </div>
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}

              {guideTab === 'metrics' && (
                <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(460px, 1fr))', gap: '0.9rem' }}>
                  {OPTIONS_SCREENER_GUIDE.metrics.map((m, idx) => (
                    <div
                      key={idx}
                      style={{
                        padding: '1rem 1.1rem',
                        borderRadius: '10px',
                        background: 'rgba(15, 23, 42, 0.82)',
                        border: '1px solid rgba(148, 163, 184, 0.18)',
                        display: 'flex',
                        flexDirection: 'column',
                        gap: '0.5rem'
                      }}
                    >
                      <div style={{ fontSize: '0.88rem', fontWeight: 700, color: '#f8fafc' }}>
                        {m.name}
                      </div>
                      <code
                        style={{
                          padding: '0.38rem 0.65rem',
                          borderRadius: '6px',
                          background: 'rgba(2, 6, 23, 0.8)',
                          border: '1px solid rgba(56, 189, 248, 0.22)',
                          color: '#38bdf8',
                          fontSize: '0.73rem',
                          fontFamily: 'monospace'
                        }}
                      >
                        {m.formula}
                      </code>
                      <div style={{ fontSize: '0.73rem', fontFamily: 'monospace', color: '#fbbf24', fontWeight: 600 }}>
                        Thresholds: {m.thresholds}
                      </div>
                      <div style={{ fontSize: '0.79rem', color: '#94a3b8', lineHeight: 1.5 }}>
                        {m.desc}
                      </div>
                    </div>
                  ))}
                </div>
              )}

              {guideTab === 'vectors' && (
                <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(460px, 1fr))', gap: '0.9rem' }}>
                  {OPTIONS_SCREENER_GUIDE.vectors.map((v, idx) => (
                    <div
                      key={idx}
                      style={{
                        padding: '1rem 1.1rem',
                        borderRadius: '10px',
                        background: 'rgba(15, 23, 42, 0.82)',
                        border: `1px solid ${v.color}45`,
                        display: 'flex',
                        flexDirection: 'column',
                        gap: '0.5rem'
                      }}
                    >
                      <div>
                        <span
                          style={{
                            padding: '0.24rem 0.7rem',
                            borderRadius: '6px',
                            background: `${v.color}20`,
                            color: v.color,
                            border: `1px solid ${v.color}55`,
                            fontWeight: 700,
                            fontSize: '0.8rem',
                            fontFamily: 'monospace'
                          }}
                        >
                          {v.badge}
                        </span>
                      </div>
                      <code
                        style={{
                          padding: '0.38rem 0.65rem',
                          borderRadius: '6px',
                          background: 'rgba(2, 6, 23, 0.8)',
                          border: '1px solid rgba(148, 163, 184, 0.16)',
                          color: '#e2e8f0',
                          fontSize: '0.73rem',
                          fontFamily: 'monospace'
                        }}
                      >
                        Trigger: {v.trigger}
                      </code>
                      <div style={{ fontSize: '0.79rem', color: '#94a3b8', lineHeight: 1.5 }}>
                        {v.explanation}
                      </div>
                    </div>
                  ))}
                </div>
              )}

              {guideTab === 'liveFlow' && (
                <div style={{ display: 'grid', gridTemplateColumns: '1fr', gap: '0.85rem' }}>
                  {OPTIONS_SCREENER_GUIDE.liveFlow.map((lf) => {
                    const isCurrentLive = liveStripMode === lf.id;
                    return (
                      <div
                        key={lf.id}
                        style={{
                          padding: '0.95rem 1.1rem',
                          borderRadius: '10px',
                          background: isCurrentLive ? 'rgba(30, 41, 59, 0.92)' : 'rgba(15, 23, 42, 0.78)',
                          border: `1px solid ${isCurrentLive ? lf.color : 'rgba(148, 163, 184, 0.18)'}`,
                          display: 'flex',
                          flexDirection: 'column',
                          gap: '0.55rem'
                        }}
                      >
                        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.5rem' }}>
                          <span
                            style={{
                              padding: '0.24rem 0.7rem',
                              borderRadius: '6px',
                              background: `${lf.color}20`,
                              color: lf.color,
                              border: `1px solid ${lf.color}60`,
                              fontWeight: 700,
                              fontSize: '0.81rem',
                              fontFamily: 'monospace'
                            }}
                          >
                            {lf.badge}
                          </span>
                          <button
                            type="button"
                            data-testid={`guide-open-live-${lf.id}`}
                            onClick={() => {
                              setLiveStripMode(lf.id);
                              setShowLiveUnusualBullish(true);
                              setShowGuideModal(false);
                            }}
                            style={{
                              padding: '0.28rem 0.72rem',
                              borderRadius: '6px',
                              border: `1px solid ${lf.color}80`,
                              background: isCurrentLive ? lf.color : `${lf.color}18`,
                              color: isCurrentLive ? '#020617' : lf.color,
                              fontWeight: 700,
                              fontSize: '0.73rem',
                              cursor: 'pointer'
                            }}
                          >
                            {isCurrentLive ? '✓ Active Scanner' : 'Open Scanner →'}
                          </button>
                        </div>

                        <div
                          style={{
                            padding: '0.45rem 0.72rem',
                            borderRadius: '6px',
                            background: 'rgba(2, 6, 23, 0.78)',
                            border: '1px solid rgba(148, 163, 184, 0.15)',
                            fontFamily: 'monospace',
                            fontSize: '0.73rem',
                            color: '#e2e8f0'
                          }}
                        >
                          <strong style={{ color: '#38bdf8' }}>Exact Rule: </strong>{lf.formula}
                        </div>

                        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(240px, 1fr))', gap: '0.75rem', fontSize: '0.78rem', lineHeight: 1.5 }}>
                          <div>
                            <div style={{ color: '#f8fafc', fontWeight: 700, marginBottom: '2px' }}>🔍 What It Detects</div>
                            <div style={{ color: '#94a3b8' }}>{lf.meaning}</div>
                          </div>
                          <div>
                            <div style={{ color: '#fbbf24', fontWeight: 700, marginBottom: '2px' }}>🏷️ Key Badges</div>
                            <div style={{ color: '#94a3b8' }}>{lf.badges}</div>
                          </div>
                          <div>
                            <div style={{ color: '#10b981', fontWeight: 700, marginBottom: '2px' }}>🎯 Trade Playbook</div>
                            <div style={{ color: '#94a3b8' }}>{lf.playbook}</div>
                          </div>
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
