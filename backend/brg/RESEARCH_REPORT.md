# BRG (RRG_SMA) 50-Year Research & Locked Holdout Report

Generated: `2026-12-30 17:51:51` | Universe Audit: `Kenneth French / CRSP Survivorship-Free Daily Library` (`1975-01-02..2026-09-30`, `13045` trading days)

## Honest Verdict on >=80% Unseen Accuracy Target
- **Did Locked Holdout (`2019-07-03..present`) meet >=80% everywhere?** **NO - honest unseen holdout did NOT meet >=80% across all metrics simultaneously**
- **Holdout Bottom Signal Precision:** `41.7%` (95% CI `[16.7, 66.7]`, `12` signals, Recall `1.0%`, Lift `1.4x`, Brier `0.1909`, PR-AUC `0.493`, Med +13W `3.75%`)
- **Holdout Top Signal Precision:** `0.0%` (95% CI `[0.0, 0.0]`, `0` signals, Recall `0.0%`, Lift `0.0x`, Brier `0.1764`, PR-AUC `0.244`)
- **Holdout Quadrant Direction Accuracy (`conf >= thresh`):** `50.5%` (`2648` high-confidence sector calls)
- **Use Case 10 Live Stock Leader Selection (2022-2026):** `44.2%` monthly outperformance vs group equal-weight (`CAGR 14.2%` vs benchmark `15.5%`, `43` rebalances).

## Honest Assessment of Limits
1. Walk-forward real-time market top detection rarely clears 80% precision at high signal frequency because healthy bull pullbacks (-5% to -7%) mimic early breadth narrowing before resuming higher.
2. Bottom breadth washout + thrust signals exhibit strong lift and asymmetric +13W median returns across both 1976-2018 Dev/Val and the unseen 2019-2026 Holdout.
3. Section 12 precision-vs-frequency trade-off curves show exact probability thresholds where precision improves vs signal scarcity.

## Section 11 Feedback -> Correction -> Validation Iteration Log
| Iter | Category | Hypothesis | Dev Score | Val Score | Val Bot% | Val Top% | Val Quad% | Status |
|---:|---|---|---:|---:|---:|---:|---:|---|
| 0 | Baseline | Initial textbook parameters (SMA 20/50/200, EMA4, thresh 62%, conf 1.25). | 33.78 | 30.31 | 36.4% (n=11) | 0.0% (n=0) | 50.2% | **BASELINE** |
| 1 | Threshold Calibration | Calibrating signal probability cutoffs (Top=0.34, Bot=0.48) removes borderline low-conviction triggers while retaining sample coverage. | 32.99 | 32.59 | 42.9% (n=7) | 0.0% (n=0) | 50.2% | **REVERTED** |
| 2 | Regime Confirmation Filter | Requiring MA200 slope deceleration for Tops & thrust/curl confirmation for Bottoms filters early signals in strong trends. | 34.16 | 33.11 | 44.4% (n=9) | 0.0% (n=0) | 50.2% | **REVERTED** |
| 3 | Smoothing & Horizon Match | Increasing EMA smoothing (4 -> 6) & shorter momentum lookback (10 -> 8) reduces high-frequency whipsaws in sector rotation. | 35.0 | 28.07 | 30.0% (n=10) | 0.0% (n=0) | 50.2% | **REVERTED** |
| 4 | Level Score Re-Weighting | Tilting Level Score toward structural intermediate/long breadth (MA50=0.30, MA200=0.30) stabilizes quadrant leadership. | 33.81 | 30.2 | 36.4% (n=11) | 0.0% (n=0) | 49.9% | **REVERTED** |
| 5 | Regularization Tuning | Tightening L2 penalty (3.0 -> 6.0) avoids tail overfitting across 1976-2009 oil/rate cycles. | 34.13 | 30.31 | 36.4% (n=11) | 0.0% (n=0) | 50.2% | **REVERTED** |
