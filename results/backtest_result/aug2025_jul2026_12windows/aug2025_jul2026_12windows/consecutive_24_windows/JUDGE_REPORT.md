# Roostoo strategy: historical 14-day tests (consecutive)

**Source:** Binance spot 4-hour OHLCV, July 15 2025 to July 15 2026 UTC.
**Strategy:** Original archived Roostoo portfolio scoring/weights (unchanged).
**Trading simulation:** 4-hour close signals, next-open trades, taker fee and slippage charged per traded dollar.
**Test windows:** consecutive non-overlapping 14-day windows (24 windows). Each starts flat with $100,000.
**Comparison:** BTC buy-and-hold over the same window (initial entry cost included).

## Results

| Window | Strategy | BTC hold | Sharpe* | Sortino* | Max drawdown | Orders |
|---|---:|---:|---:|---:|---:|---:|
| 2025-08-01 | -2.92% | +2.06% | -3.50 | -3.56 | -4.70% | 51 |
| 2025-08-15 | -4.65% | -4.96% | -5.98 | -5.13 | -5.30% | 47 |
| 2025-08-29 | -0.80% | +2.47% | -1.24 | -1.22 | -4.99% | 51 |
| 2025-09-12 | +2.60% | -5.73% | 3.51 | 3.50 | -3.39% | 51 |
| 2025-09-26 | -3.65% | +11.49% | -5.93 | -4.95 | -5.03% | 61 |
| 2025-10-10 | -4.78% | -9.63% | -3.44 | -3.74 | -9.68% | 69 |
| 2025-10-24 | +1.26% | -8.04% | 1.33 | 1.56 | -3.23% | 55 |
| 2025-11-07 | -3.65% | -14.62% | -4.21 | -4.29 | -6.28% | 46 |
| 2025-11-21 | -8.05% | +6.15% | -11.18 | -10.56 | -8.34% | 61 |
| 2025-12-05 | -0.20% | -7.24% | -0.17 | -0.19 | -4.05% | 54 |
| 2025-12-19 | -5.08% | +3.76% | -7.48 | -5.87 | -5.08% | 56 |
| 2026-01-02 | +1.92% | +7.49% | 2.42 | 2.42 | -2.72% | 49 |
| 2026-01-16 | +0.86% | -11.56% | 1.44 | 1.94 | -3.33% | 56 |
| 2026-01-30 | +1.45% | -21.81% | 1.57 | 1.58 | -5.87% | 54 |
| 2026-02-13 | -8.42% | +1.71% | -9.24 | -8.52 | -11.56% | 61 |
| 2026-02-27 | -1.93% | +4.40% | -3.01 | -2.54 | -3.54% | 46 |
| 2026-03-13 | -1.16% | -2.56% | -1.96 | -1.93 | -2.45% | 49 |
| 2026-03-27 | -2.24% | +4.19% | -4.23 | -3.84 | -3.99% | 56 |
| 2026-04-10 | -2.24% | +8.88% | -7.26 | -6.40 | -2.87% | 50 |
| 2026-04-24 | +2.64% | +2.11% | 6.00 | 6.92 | -1.25% | 46 |
| 2026-05-08 | -1.26% | -3.10% | -2.78 | -2.63 | -2.61% | 57 |
| 2026-05-22 | -1.15% | -17.79% | -2.48 | -2.33 | -2.31% | 63 |
| 2026-06-05 | +2.05% | -1.57% | 3.41 | 3.37 | -2.22% | 55 |
| 2026-06-19 | +6.84% | -2.34% | 12.33 | 14.39 | -1.22% | 24 |

## Summary

- Average 14-day return: **-1.36%**
- Median 14-day return: **-1.21%**
- Positive windows: **8/24**
- Worst / best window: **-8.42% / +6.84%**
- Windows outperforming BTC: **14/24**

## Methodological limits

- *Sharpe and Sortino are annualized from only 14 days per window and can be unstable; do not compare directly with live competition scores.*
- This uses historical Binance spot data, not actual Roostoo fills, bid/ask, or collateral accounting.
- Trading fees/slippage are modeled, not observed. Short collateral and exchange minimums are not simulated exactly.
- Windows do not overlap within this report, but share market history and are not statistically independent in the strict sense.
- These months were specified in advance. No parameters are tuned in this script; historical results do not guarantee future performance.
- A production comparison must verify that the AWS live strategy code and configuration match this archived strategy.
- The initial warm-up starts July 15, 2025. The final window is marked to the July 15, 2026 opening price; no forced liquidation fee is included.
