# Roostoo Quant — Momentum Trading with Risk-Controlled Execution

A systematic cryptocurrency trading project for the Roostoo Quant Trading Hackathon.

Repository: `cugo1234/roostoo_quant_2026` — private, with judge access provided separately.

## Overview

Our bot looks for short-horizon momentum across cryptocurrencies, then converts those signals into a portfolio with explicit position limits and transaction-cost assumptions. It combines relative performance, each coin's own trend, and its position within a recent trading range. Volatility determines how we distribute capital, while a market-stress indicator controls how much exposure we take overall.

The system uses completed four-hour Binance spot candles for signals and Roostoo for account information and execution. Its normal rebalance interval is six completed candles, or approximately one day. Between decision points, the live loop checks data and account state; it is not designed to trade on every price update or exploit latency.

The intended portfolio can hold up to two long and two short positions, provided shorting is permitted and the account has sufficient collateral. A target portfolio is only a trading intention: the actual portfolio depends on accepted orders, fills, and available balances. This distinction is particularly important because the supplied diagnostics include a short order that was skipped for insufficient USD balance.

This README explains the strategy, how it maps to the code, how we evaluate it, and where the current evidence is incomplete. Parameters and implementation details below follow the supplied project documentation. They should be checked against the final submitted commit and the version running on AWS; this document is not an independent source-code audit.

## 1. Why we chose this strategy

We start with three questions:

1. Which coins are stronger or weaker than their peers?
2. Is each coin moving up or down relative to its own recent history?
3. Is its price near the top or bottom of its recent trading range?

These questions overlap, but they are not interchangeable. A coin can outperform the market while still falling in absolute terms. It can also have positive recent returns without being close to a breakout. Combining the three views gives us a more complete description of price behaviour than any one measure alone.

Our hypothesis is that some short-horizon trends persist long enough to be traded after costs. Relative strength guides selection, own-price momentum adds trend information, and the range-position signal helps distinguish where price sits within its recent movement. This is a hypothesis, not an established edge: reversals, sideways markets, and transaction costs can make the strategy lose money.

We use four-hour candles and roughly daily decisions to avoid making the strategy depend on very fast execution. That choice does not eliminate turnover, so we also use a rank-retention buffer and a minimum trade-size threshold.

### Relation to earlier experiments

An earlier experiment considered `Cov(BTC, ETH) / Corr(BTC, ETH)`. With consistent observations and estimators, and nonzero correlation, that ratio equals the product of the two return standard deviations. It is therefore a volatility-scale measure, not a regression intercept or slope.

The documented final strategy does not use that ratio as its alpha. Correlation instead enters the market-stress calculation, where it helps describe whether assets are moving together.

The research background includes *Time Series Momentum* by Moskowitz, Ooi and Pedersen (2012), and *Returns to Buying Winners and Selling Losers* by Jegadeesh and Titman (1993). These provide context for the momentum hypothesis; our cryptocurrency implementation is not a replication of either paper.

## 2. How we curate the portfolio

The portfolio is built in a fixed sequence: determine which assets are usable, calculate scores, select holdings, assign risk budgets, and compare targets with the actual account.

### 2.1 Eligible assets and data

The live universe begins with eligible `/USD` pairs from Roostoo's `/v3/exchangeInfo`. The system attempts to map those pairs to Binance symbols—for example, `COIN/USD` to `COINUSDT`—to obtain historical signal candles. Assets without usable history are excluded. Universe and volume-eligibility settings are documented in `config/universe.yaml`; the exact volume threshold should be read from the submission configuration.

We use Binance spot OHLCV at a four-hour interval and discard the newest potentially incomplete candle. The longest principal momentum and volatility windows are 42 bars, approximately seven days, with any additional observations required for return calculations. Historical data can supply this warm-up before live trading begins.

Binance is the signal source, not the execution venue. Orders are sized and executed using Roostoo account information and prices. Differences between the two venues remain a source of basis and execution risk.

### 2.2 Signal definitions

Let `P(i, t)` be the last completed closing price for asset `i`. Its return over `k` bars is:

```text
lookback_return = latest_completed_close / close_k_bars_ago - 1
```

The documented configuration uses the following components:

| Component | Window | Purpose |
| --- | --- | --- |
| Cross-sectional momentum | 6, 18 and 42 bars | Compare recent performance across available assets |
| Time-series momentum | 18 bars | Describe each asset's own recent trend |
| Breakout/range position | 20 bars | Locate price within its recent high–low range |
| Return volatility | 42 bars | Size positions and inform risk calculations |

The raw cross-sectional momentum blend is:

```text
CS_raw = 0.20 * return_6_bars
       + 0.50 * return_18_bars
       + 0.30 * return_42_bars
```

The scoring helpers rank or normalize component inputs across available assets. The final ensemble combines the resulting component scores:

```text
final_score = 0.50 * cross_sectional_score
            + 0.25 * time_series_score
            + 0.25 * breakout_score
```

The normalization matters: these terms should not all be read as raw percentage returns. Exact transformations, missing-value handling, and ties are defined by the signal code rather than by the shorthand equations above.

### 2.3 Which assets we hold

The strategy targets up to two of the highest-ranked assets on the long side and up to two of the lowest-ranked assets on the short side. Middle-ranked assets receive zero target weight. Short targets are conditional on competition rules and account permissions.

A two-rank retention buffer lets an existing holding tolerate a small ranking deterioration before replacement. The reason is practical: replacing one asset with another for a marginal score difference can generate two trades without a meaningful improvement in the portfolio.

The original general framework discusses both equal-weight and risk-adjusted portfolios. The more specific submission documentation identifies inverse-volatility sizing as the configured strategy, so that is the method described here. Equal weighting remains a research alternative, not an additional live allocation rule.

### 2.4 How much we allocate

Within each side, proposed weights are proportional to inverse estimated return volatility:

```text
proposed_weight is proportional to 1 / estimated_return_volatility
```

This gives less capital to more volatile assets before position caps are applied. Absolute target weight is capped at 30% of portfolio NAV per asset. The precise cap and redistribution procedure is implemented in `portfolio/construct.py`.

The long share of the gross budget responds to BTC's 18-bar momentum and the fraction of assets trending upward, with bounds of 40%–60%. The remainder is assigned to the short side. Having two longs and two shorts therefore does not imply equal dollar exposure or a market-neutral portfolio.

Total gross exposure is the sum of absolute position weights:

```text
gross_exposure = sum of absolute position weights
```

It is not the same as net exposure, and it does not measure the account's free cash or collateral requirement.

### 2.5 Market-stress scaling

The stress indicator combines recent market volatility relative to its longer-window level with recent average cross-asset correlations. Its implementation is in `signals/correlation_regime.py`.

| Stress score | Maximum intended gross exposure |
| --- | ---: |
| Below 0.50 | 100% of NAV |
| From 0.50 to below 0.80 | 60% of NAV |
| 0.80 or higher | 35% of NAV |
| Unavailable | 60% of NAV |

The purpose is to reduce the amount at risk when volatility rises or diversification weakens. It is not a guaranteed drawdown limit, and a sudden shock can occur before the indicator reacts.

### 2.6 Rebalancing and exits

Normal rebalancing occurs every six completed four-hour candles, subject to the persisted last-rebalanced-bar check. The configuration skips proposed per-asset changes smaller than 5% of NAV (`min_trade_weight: 0.05`). This is a turnover-control threshold, not a stop-loss.

Positions change as rankings, target weights, eligibility, and exposure budgets change. The planner is designed to close opposing exposure before opening a position in the other direction. Small target adjustments may be skipped, so actual holdings can differ from target weights.

A `FORCE_REBALANCE` override is available for controlled startup or diagnostics. It is not the normal trading schedule.

## 3. How the idea becomes code and orders

The architecture separates signal calculation, portfolio construction, execution planning, and API communication. This lets us inspect where a trading decision came from instead of treating the bot as one large script.

```text
Roostoo universe, prices, balances and open shorts
                         +
            Completed Binance 4-hour candles
                         |
                  Calculate asset scores
                         |
             Select long and short candidates
                         |
       Apply volatility weights, caps and stress budget
                         |
           Compare targets with actual holdings
                         |
         Apply trade-size and precision checks
                         |
        Plan closes, reductions and new positions
                         |
            Submit orders or run without sending
                         |
             Record responses and account state
```

| File or directory | Role |
| --- | --- |
| `config/default.yaml` | Strategy parameters, risk settings and modeled costs |
| `config/universe.yaml` | Research universe and eligibility/data settings |
| `signals/ensemble.py` | Combine momentum and breakout components |
| `signals/correlation_regime.py` | Calculate market stress |
| `portfolio/construct.py` | Convert selections into target weights |
| `execution/planner.py` | Convert target differences into proposed orders |
| `execution/executor.py` | Send orders and log responses |
| `live/bot.py` | Coordinate live data, decisions, state and execution |
| `roostoo/client.py` | Authenticate requests and communicate with Roostoo |
| `backtest/` | Historical simulation and evaluation |
| `scripts/` | Research, preflight and live entry points |

Module paths in the table are relative to `src/roostoo_quant/`, except configuration and scripts.

### Account-aware execution

The live loop reads balances and short positions from Roostoo before planning trades. Orders are rounded to exchange precision and checked against minimum order values. The planner supports spot buys/sells and short opens/closes where permitted.

The documented client uses millisecond timestamps, sorted parameters, HMAC-SHA256 signing, `RST-API-KEY` and `MSG-SIGNATURE` headers, and form-encoded signed POST requests. Spot orders use `/v3/place_order`; short handling uses the documented `/v6/short_*` endpoints. An HTTP 200 response is not enough to establish success: the response body can still contain `Success: false`.

The state file, `logs/state.json`, records the last rebalanced bar before order submission to reduce duplicate batches after a restart. This has a trade-off: a crash partway through a batch can leave the account only partly rebalanced. Durable order-level records and reconciliation are still necessary. Planned orders and responses are recorded in `logs/trade_ledger.jsonl`.

## 4. Backtesting and research

A live script tells us whether the system can attempt trades. It does not tell us whether the strategy has a useful edge. We therefore separate software tests, synthetic tests, historical-market backtests, and forward/live observations.

### Research workflow

The documented workflow is:

1. Download and cache historical Binance spot candles, accounting for listing dates and unavailable observations.
2. Align OHLCV panels and calculate candidate signals.
3. Compare candidate strategies and parameters on research and validation periods.
4. Simulate trades with a one-bar signal-to-execution delay, fees, and slippage.
5. Evaluate walk-forward periods and a final holdout without retuning on its outcome.
6. Run robustness checks and report net performance, exposure, turnover, and cost drag.

The wider research suite includes 14-day rolling tournament windows, fee/slippage sensitivity, rebalance sensitivity, regime analysis, component-removal tests, block-bootstrap diagnostics, gap shocks, and asset-staleness scenarios. Their presence in the framework is not evidence that the final strategy passed them; the actual outputs must accompany the submission.

### Timing and bias control

The one-bar delay is intended to avoid forming a signal from a completed bar and assuming an earlier execution using that information. The final report should state the actual signal timestamp, simulated execution price, and when costs are deducted.

We also need to distinguish a current tradable universe from a historical point-in-time universe. Restricting a long backtest to today's surviving assets can introduce survivorship bias. Listing-date filters help with availability but do not, by themselves, resolve every universe-selection issue.

### What results should show

Each report should identify the data dates, strategy configuration, exact commit, annualization convention, benchmark assumptions, and whether returns are net of costs. Training, validation, and holdout results should appear separately.

We report total return, Sharpe, Sortino, Calmar, maximum drawdown, turnover, trade counts, exposure, and transaction-cost drag. Short-window annualized ratios can be unstable; they should be presented with the sample length, not as standalone proof of quality.

## 5. Maker/taker fees and slippage

Transaction costs are part of the strategy evaluation, not a deduction added after choosing the best-looking result.

The supplied configuration describes these default model assumptions:

| Cost | Assumed rate |
| --- | ---: |
| Spot market/taker fee | 0.10% |
| Maker fee | 0.05% |
| Short-open fee | 0.10% |
| Short-close fee | 0.10% |
| Slippage | 0.02%, or 2 basis points |

These are backtest assumptions, not verified rates for every live fill. Actual fee treatment, collateral restrictions, and any funding costs need to be checked against the competition account and exchange records.

For each fill, the fee concept is:

```text
fee = abs(filled_quantity * execution_price) * applicable_fee_rate
```

The fee applies to the amount traded, not the entire portfolio. Opening and closing both incur costs under the configured assumptions.

A limit order should not automatically be treated as a maker fill: the classification depends on whether it provides or consumes liquidity under the venue's rules. The final backtest report must disclose the maker/taker classification used. If passive fills are not explicitly modeled, a configured maker rate alone is not evidence that maker execution was achieved.

Slippage represents an additional execution disadvantage. If modeled as an adjusted fill price, it should not also be charged as the same separate cash deduction. The implementation should make this accounting traceable.

The rank buffer and 5%-NAV trade-change threshold are intended to reduce marginal transactions. Their effectiveness should be judged by net performance and missed opportunities together, rather than by lower turnover alone.

## 6. Risk management and operational limits

Our main documented controls are:

- A 30% absolute per-asset target-weight cap.
- Maximum intended gross exposure of 1× NAV, reduced in stressed conditions.
- Up to two selected assets per side.
- Inverse-volatility sizing within each side.
- Rank retention and minimum trade-change thresholds.
- Completed-candle checks, exclusion of unavailable data, and a failure when fewer than two usable series remain.
- Account reads, order-size checks, state tracking, and execution logs.

These address concentration, exposure, turnover, and some operational errors. They do not remove correlated losses, price gaps, stale-data risk, API failures, or liquidity constraints. Four holdings can still be highly correlated.

### A risk helper is not necessarily a live safeguard

`portfolio/risk.py` contains a daily-loss/drawdown multiplier with documented thresholds of 5% daily loss and 8% drawdown. The supplied submission notes state that the original live `run_once()` does not invoke it. We therefore do not describe it as an active live stop-loss or drawdown circuit breaker.

If this overlay is added to live execution later, its behaviour should be tested and the README updated to match the deployed code.

### Short collateral and cash allocation

A target gross exposure below 1× does not prove that a portfolio can be funded or that it satisfies every competition rule. Short opening requires available USD collateral and fees; long purchases can consume cash needed for those orders.

The supplied 7 October 2026 diagnostic reported USD free and locked balances of zero, and a proposed `UNI/USD` short of approximately $25.4k was skipped for insufficient balance. This identifies a real execution limitation in that diagnostic, not a filled trade.

Account funding and cash reservation across long/short orders must be resolved and evidenced. A more complete execution process would reserve collateral and fees before placing new orders, verify fills, refresh balances, and reconcile partial batches. Those steps should not be advertised as completed improvements without code and log evidence.

## 7. What the current evidence establishes

The following results are reported in the supplied submission notes. They have not been independently rerun while preparing this merged README.

| Reported evidence | What it establishes | Important limit |
| --- | --- | --- |
| Package installation/import checks and included unit tests | Software components can be exercised | Not evidence of profitability or correct live fills |
| Synthetic smoke test: +15.94% return, Sharpe 2.72 | The simulation produced statistics on artificial data | Not historical-market or live performance |
| Real-data diagnostic: −1.94%, 14 July–1 August 2026 | An unfavorable result on one short historical sample | Requires reproduction from the submitted commit and archived inputs |
| Successful API preflight | Connectivity and authenticated reads | Not sufficient funds or accepted trades |
| Zero USD balance and skipped short in the 7 October diagnostic | A funding constraint was encountered | Not a current account-status claim |
| Observed background Python process | The process existed at that observation time | Not continuous health or proof of trading |

We do not use the synthetic result as evidence of an investment edge. We also do not hide the negative historical diagnostic. Neither provides enough evidence to make a strong claim about future performance.

Verified final live NAV, live return, Sharpe, Sortino, Calmar, drawdown, active trading days, and filled-order counts were not supplied. They remain unreported rather than being estimated or invented.

### Evidence to include with the final submission

| Item | Required source |
| --- | --- |
| Live start/end dates and active trading days | Accepted/filled exchange trade history, with timezone stated |
| Initial/final NAV and net return | Account or competition NAV history |
| Live risk ratios and maximum drawdown | NAV series and calculation method |
| Filled, rejected and skipped orders | Exchange history and sanitized execution ledger |
| Historical and holdout performance | Dated reports generated from the final commit |
| Walk-forward and robustness outcomes | Research outputs and run configuration |
| Version actually deployed | Git commit matching AWS code |

A useful judge-facing example is one actual rebalance: show the available data, scores, selected assets, constrained target weights, differences from existing holdings, planned orders, exchange responses, fees, and resulting balances. This makes the connection between the investment idea and its implementation visible.

## 8. Reproducing the project

Run commands from the repository root. The supplied setup specifies Python 3.10 or later.

### Install and test

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pip install -e .
python -m pytest -q
```

### Research

```bash
python scripts/discover_universe.py
python scripts/download_data.py
python scripts/run_backtest.py
python scripts/run_full_research.py
```

Include the actual generated reports under `results/`, or document their location and reproducible generation procedure. A folder name is not a substitute for results.

### Credentials and read-only preflight

```bash
cp .env.example .env
```

Add credentials locally:

```dotenv
ROOSTOO_API_KEY=your_api_key_here
ROOSTOO_SECRET_KEY=your_secret_key_here
ROOSTOO_BASE_URL=https://mock-api.roostoo.com
```

Then run:

```bash
python scripts/preflight_competition.py
```

Preflight is documented as read-only and does not place orders. Keep the server clock synchronized for signed requests. Never commit `.env`, tokens, or private keys; rotate credentials that have been exposed.

### Live operation

The documented controls are `LIVE_TRADING=0` to disable order sending, and `LIVE_TRADING=1` with `ROOSTOO_ENV=competition` and `ROOSTOO_LIVE_TRADING_CONFIRM=YES` to permit competition order submission.

```bash
# One live decision cycle; --once is not itself a dry-run switch.
python scripts/run_live.py --once

# Continuous operation.
python scripts/run_live.py
```

Research reproduction does not require live trading. Before enabling orders, confirm the environment, permissions, funded account, and risk configuration. Monitor exchange history and account state as well as process logs.

## 9. Competition and submission notes

The supplied submission notes report an organizer update allocating 50% of assessment to portfolio risk-adjusted ratios and 50% to repository quality, strategy explanation, implementation, and evidence. The reported ratio mix is 40% Sortino, 30% Sharpe, and 30% Calmar, subject to the organizer's calculation rules.

They also report that fewer than eight active trading days and HFT/latency-arbitrage activity attract scoring penalties rather than automatic disqualification. These details come from the organizer announcement described in the supplied material; they have not been independently verified here. Eligibility, shorting permissions, and other constraints must be checked against the latest handbook.

The supplied deadline is 15 October 2026 at 12:00 Hong Kong time (UTC+8). Keep the repository private and share it with the designated judge accounts. Do not assume that a running bot satisfies the active-day requirement: that needs the final exchange trade history.

## 10. Limitations

This project is a research and execution system for a mock competition, not a promise of profitable trading. Its main limitations are the Binance–Roostoo data mismatch, uncertain execution and collateral assumptions, momentum reversals, repeated-testing risk, partial-batch recovery, and incomplete verified live evidence.

The strongest submission is not the one with the most optimistic headline. It is the one where judges can follow the hypothesis into the code, reproduce the evaluation, and distinguish intended targets from trades that actually happened.
