# Breadth Rotation Graph (`RRG_SMA` / BRG)

## Overview
Plots each GICS Sector, Custom Theme, and Size Bucket in StockCharts-style RRG quadrant space using **internal Moving Average Breadth & Trend Health** rather than price relative strength:
- **X-Axis (`BR-Ratio`, centered at 100):** Rolling 252D z-score (`+-1 SD = +-2 pts`) of composite Breadth Level Score (`pct_above[20/50/200]`, `pct_rising[50/200]`, median MA spread) vs benchmark (or self in Absolute mode).
- **Y-Axis (`BR-Momentum`, centered at 100):** Rolling 252D z-score of momentum & rate-of-change of `BR-Ratio`, MA slope acceleration, and MA spread expansion/contraction.

## Quadrants & Signals
- **Leading (X>=100, Y>=100):** Broad participation with accelerating MA slopes & expanding spreads.
- **Weakening (X>=100, Y<100):** Elevated breadth beginning to narrow / decelerate (rotation warning).
- **Lagging (X<100, Y<100):** Sub-benchmark breadth and negative slope momentum.
- **Improving (X<100, Y>=100):** Recovering internal thrust curling upward from lows.

## Limitations & Survivorship Disclosure
- **50Y Engine (`1976-2026`):** Uses CRSP-derived Kenneth French 49-Industry & Size daily portfolios (survivorship-free; delisted returns included). Because CRSP public tables provide sub-industry aggregates rather than individual stock OHLCV prior to 2021, 50-year breadth measures sub-industry breadth across the 49 CRSP groups.
- **Live Single-Stock Engine (`2021-2026`):** Uses local DuckDB/Parquet (`daily_ohlcv.parquet`), which lacks delisted stocks prior to 2021; custom themes carry `5Y_THEME` (`limited_history`) flags.
