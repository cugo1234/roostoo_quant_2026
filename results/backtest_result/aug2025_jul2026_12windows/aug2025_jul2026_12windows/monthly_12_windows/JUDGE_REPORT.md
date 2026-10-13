# Roostoo strategy: historical 14-day tests (monthly)

**Source:** Binance spot 4-hour OHLCV, July 15 2025 to July 15 2026 UTC.
**Strategy:** Original archived Roostoo portfolio scoring/weights (unchanged).
**Trading simulation:** 4-hour close signals, next-open trades, taker fee and slippage charged per traded dollar.
**Test windows:** 1st–14th of each month (12 windows). Each starts flat with $100,000.
**Comparison:** BTC buy-and-hold over the same window (initial entry cost included).

## Results

| Window | Strategy | BTC hold | Sharpe* | Sortino* | Max drawdown | Orders |
|---|---:|---:|---:|---:|---:|---:|
| 2025-08-01 | -2.92% | +2.06% | -3.50 | -3.56 | -4.70% | 51 |
| 2025-09-01 | +3.37% | +6.36% | 5.08 | 5.19 | -2.21% | 51 |
| 2025-10-01 | -1.43% | -1.01% | -0.95 | -0.89 | -8.39% | 65 |
| 2025-11-01 | -2.08% | -13.80% | -1.71 | -1.93 | -7.14% | 51 |
| 2025-12-01 | -4.57% | -2.54% | -7.18 | -6.65 | -5.52% | 55 |
| 2026-01-01 | -2.57% | +10.48% | -2.56 | -2.33 | -5.96% | 50 |
| 2026-02-01 | +2.05% | -11.43% | 2.05 | 2.09 | -7.53% | 53 |
| 2026-03-01 | -1.15% | +6.20% | -1.86 | -1.63 | -3.54% | 40 |
| 2026-04-01 | -2.58% | +8.43% | -5.83 | -5.12 | -3.50% | 52 |
| 2026-05-01 | +1.83% | +6.09% | 3.95 | 4.24 | -1.71% | 51 |
| 2026-06-01 | +2.68% | -10.87% | 4.00 | 3.97 | -1.97% | 47 |
| 2026-07-01 | +1.91% | +10.82% | 4.26 | 4.81 | -1.03% | 51 |

## Summary

- Average 14-day return: **-0.46%**
- Median 14-day return: **-1.29%**
- Positive windows: **5/12**
- Worst / best window: **-4.57% / +3.37%**
- Windows outperforming BTC: **3/12**

## Methodological limits

- *Sharpe and Sortino are annualized from only 14 days per window and can be unstable; do not compare directly with live competition scores.*
- This uses historical Binance spot data, not actual Roostoo fills, bid/ask, or collateral accounting.
- Trading fees/slippage are modeled, not observed. Short collateral and exchange minimums are not simulated exactly.
- Windows do not overlap within this report, but share market history and are not statistically independent in the strict sense.
- These months were specified in advance. No parameters are tuned in this script; historical results do not guarantee future performance.
- A production comparison must verify that the AWS live strategy code and configuration match this archived strategy.
- The initial warm-up starts July 15, 2025. The final window is marked to the July 15, 2026 opening price; no forced liquidation fee is included.
