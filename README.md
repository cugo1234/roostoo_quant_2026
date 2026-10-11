# Roostoo Quant 2026 — Systematic Crypto Momentum & Risk-Controlled Execution

**Submission document | 2026 HK–AU–IN Roostoo Quant Trading Hackathon**  
**Repository:** `cugo1234/roostoo_quant_2026` (private judge access required)  
**Submission deadline:** **15 October 2026, 12:00 Hong Kong time (UTC+8)**  
**Status:** Research implementation and live-execution integration; **see [Evidence and known limitations](#9-evidence-and-known-limitations) before interpreting results**.

> **What this bot does:** Every four hours it updates its picture of the market. On its configured daily decision schedule, it ranks eligible cryptocurrencies using three price-based signals, targets long exposure in up to two relatively strong coins and short exposure in up to two relatively weak coins, sizes positions smaller when coins are more volatile, and reduces overall exposure when the market becomes stressed. It then compares the target portfolio with actual Roostoo holdings and prepares the necessary orders. The implementation does **not** promise positive returns.

## 1. Competition objective and revised screening rules

**Source of the screening update:** organizer announcement supplied to the team, effective for this submission. The announcement supersedes earlier statements where inconsistent. **These are organizer-supplied rules, not independently verified through an accessible public announcement.**

| Component | Weight | What the judges assess |
|---|---:|---|
| Portfolio risk-adjusted ratios | **50%** | Composite of **40% Sortino**, **30% Sharpe**, **30% Calmar** |
| Private GitHub repository, strategy explanation, code, backtest/forward-test evidence | **50%** | Robustness, viability, implementation quality, and clarity of evidence |

**Updated penalty policy:** Fewer than **8 active trading days** is a **scoring penalty, not automatic disqualification**. HFT/latency arbitrage similarly receives a **scoring penalty rather than automatic disqualification**. Our design uses four-hour candles and normally rebalances approximately daily; it is not intended as an HFT or latency-arbitrage system. **We do not claim to have met the eight-day threshold without the final exchange trade history.**

**Submission:** [Organizer submission form](https://forms.gle/crws1EgNnLaaC9B39), by **15 October 2026, 12:00 HKT**. Share the private repository with the judge accounts specified by the organizers. **Do not make it public merely to allow access.** Other original competition constraints (such as no leverage and allowable shorting) must be checked against the latest organizer handbook and actual account permissions. The bot's target gross exposure of at most 1× does not by itself prove full rule compliance.

## 2. Investment hypothesis and rationale

The strategy combines three distinct questions:

1. **Relative momentum:** Which coins have outperformed the other eligible coins over recent days?
2. **Own-price trend:** Is each coin rising or falling relative to its own past price?
3. **Breakout position:** Is the current price near the high or low of its recent trading range?

The economic hypothesis is **short-horizon continuation**: persistent investor demand and slow information incorporation may cause relatively strong coins to remain strong for a period. The opposite may apply to weak coins. These are hypotheses, **not guarantees**. Crypto markets can reverse suddenly, and fees can erase small advantages.

This architecture is **different from the teammate's original `Cov(BTC,ETH)/Corr(BTC,ETH)` experiment**. With matched estimation windows, `Cov/Corr = σ_BTC × σ_ETH` (where correlation is nonzero), which is a volatility scale product, **not a regression alpha or slope**. The deployed score does not use that ratio as its alpha. Instead, rolling correlation contributes to **market-stress detection**.

**Research inspiration (not a claim of exact replication):**
- Moskowitz, Ooi & Pedersen (2012), *Time Series Momentum*: https://doi.org/10.1016/j.jfineco.2011.11.003
- Jegadeesh & Titman (1993), *Returns to Buying Winners and Selling Losers*: https://doi.org/10.1111/j.1540-6261.1993.tb04702.x
- Roostoo API and execution conventions: https://github.com/roostoo/Roostoo-API-Documents

## 3. Exact strategy and equations

**Configuration source:** [`config/default.yaml`](config/default.yaml). These are the defaults from the original competition-ready project package; **any later AWS-only edits must be synchronized into GitHub before judging**.

### 3.1 Market data and timing

- **Signal candles:** Binance **spot** OHLCV, **4-hour** interval (`research.interval: 4h`). The live program drops the newest potentially incomplete candle.
- **Rebalance interval:** Every **6 completed four-hour candles** (approximately **24 hours**), subject to a persisted last-rebalanced-bar check. An explicit `FORCE_REBALANCE` override exists for controlled startup; it is not normal trading behavior.
- **Live universe:** Discover eligible `/USD` pairs from Roostoo `GET /v3/exchangeInfo`; attempt to map `COIN/USD` to Binance `COINUSDT` for historical signal candles. Assets without usable data are excluded. Roostoo provides the execution prices; Binance is the external signal feed.
- **Warm-up:** Longest principal signal and volatility windows are **42 four-hour bars ≈ 7 days**, plus any additional return/calculation requirements. Historical warm-up can be loaded before the competition begins.

### 3.2 Scoring

Let `P(i,t)` be coin `i`'s last completed closing price and let `R(i,t,k) = P(i,t)/P(i,t-k) - 1`.

**Cross-sectional momentum (`CS`)** uses the configured 6-, 18-, and 42-bar windows, blended as:

`CS_raw(i,t) = 0.20 × R(i,t,6) + 0.50 × R(i,t,18) + 0.30 × R(i,t,42)`

The implementation's scoring helpers normalize/rank the candidate inputs across available coins; the resulting scores are not raw percentage returns in every component.

**Time-series momentum (`TS`)** measures each coin's own trend over **18 bars** (about three days).

**Breakout (`BO`)** measures where price sits in its **20-bar** recent high/low range (approximately 3⅓ days), then applies the implementation's cross-sectional scoring.

The final score is:

`Score(i,t) = 0.50 × CS(i,t) + 0.25 × TS(i,t) + 0.25 × BO(i,t)`

**Selection:** Up to **2 highest-ranked** coins for long positions and **2 lowest-ranked** for short positions. Middle-ranked coins receive zero target weight. A **2-rank retention buffer** can keep existing positions when their rank slips slightly, avoiding excessive flipping.

### 3.3 Position sizes and market-risk scaling

**Inverse-volatility sizing:** Within each side, coins with lower estimated 42-bar return volatility receive larger proposed weights. Each asset is capped at **30% of portfolio net asset value** by absolute target weight.

**Long/short budget:** The long fraction of total gross exposure responds to BTC's 18-bar momentum and the fraction of coins trending upward, bounded by **40%–60%**. The remainder is the short budget. **Equal coin counts do not imply equal dollar weights.**

**Stress score:** A value between 0 and 1, based on (a) recent market-wide volatility compared with its longer-window level and (b) recent average correlations between coins. The exact implementation is in [`src/roostoo_quant/signals/correlation_regime.py`](src/roostoo_quant/signals/correlation_regime.py).

| Stress score | Maximum intended total gross exposure | Example on $100,000 NAV |
|---|---:|---:|
| Below 0.50 | **100%** | Up to $100,000 combined absolute long + short exposure |
| 0.50 to below 0.80 | **60%** | Up to $60,000 |
| 0.80 or higher | **35%** | Up to $35,000 |
| Stress not available | **60%** | Conservative fallback |

**Trade suppression:** Planned changes smaller than **5% of NAV** per asset are skipped (`min_trade_weight: 0.05`). This helps reduce transaction costs. The execution planner is designed to close opposing exposure before opening new exposure.

**Additional research-only guardrail:** `portfolio/risk.py` contains a daily-loss and drawdown-based multiplier (5% daily loss / 8% drawdown thresholds). **The original live `run_once()` code does not invoke that multiplier, so it must not be advertised as an active live stop-loss.**

## 4. How the code becomes orders

```text
Roostoo exchangeInfo + ticker + balance + open shorts
                         |
Binance completed 4-hour spot candles
                         |
          Score every usable coin
                         |
   Long top 2 / short bottom 2 (if allowed)
                         |
 Volatility weights + stress-based budget
                         |
Compare target holdings with actual holdings
                         |
     Minimum-size / precision checks
                         |
  Plan SELL, BUY, SHORT_CLOSE, SHORT_OPEN
                         |
   Roostoo signed API (or dry-run mode)
                         |
      Record order responses in JSONL
```

**Key code paths:**

| Responsibility | File |
|---|---|
| Live decision loop | [`src/roostoo_quant/live/bot.py`](src/roostoo_quant/live/bot.py) |
| Strategy signal | [`src/roostoo_quant/signals/ensemble.py`](src/roostoo_quant/signals/ensemble.py) |
| Momentum/breakout | [`src/roostoo_quant/signals/`](src/roostoo_quant/signals/) |
| Market stress | [`src/roostoo_quant/signals/correlation_regime.py`](src/roostoo_quant/signals/correlation_regime.py) |
| Portfolio weights | [`src/roostoo_quant/portfolio/construct.py`](src/roostoo_quant/portfolio/construct.py) |
| Convert target to orders | [`src/roostoo_quant/execution/planner.py`](src/roostoo_quant/execution/planner.py) |
| Send/log orders | [`src/roostoo_quant/execution/executor.py`](src/roostoo_quant/execution/executor.py) |
| API authentication | [`src/roostoo_quant/roostoo/client.py`](src/roostoo_quant/roostoo/client.py) |
| Backtest | [`src/roostoo_quant/backtest/`](src/roostoo_quant/backtest/) |
| Run scripts | [`scripts/`](scripts/) |

**API details:** The team adopted the organizer-provided Python signing pattern: 13-digit millisecond timestamps, parameters sorted by key, HMAC-SHA256 with the secret, `RST-API-KEY` and `MSG-SIGNATURE` headers, and `application/x-www-form-urlencoded` signed POST bodies. Spot orders use `/v3/place_order`; shorts use `/v6/short_open`, `/v6/short_close`, and `/v6/short_positions` where permitted. A response with HTTP 200 can still contain `Success: false` and must be checked. See the [Roostoo API documentation](https://github.com/roostoo/Roostoo-API-Documents).

**Important execution limitation:** The current planner's *target* is limited to 1× gross exposure, but live short opening requires **free USD collateral plus fees**. The team's AWS diagnostic on **7 October 2026** showed a proposed `SHORT_OPEN` on `UNI/USD` of roughly **$25.4k** being **skipped for insufficient balance**. The exchange-account funding, cash reservation across long and short orders, and final accepted-order history must be verified. **A generated target or a running Python process is not proof of an executed trade.**

## 5. Research design and backtesting

The repository implements a **research workflow**, not just a live trading script:

1. Download/cache historical Binance spot candles for a documented research universe (`config/universe.yaml`). Respect approximate listing dates and missing observations.
2. Build open/high/low/close/volume panels on aligned timestamps.
3. Calculate candidate signals and compare alternatives rather than choosing a strategy solely because it performed well on the full sample.
4. Simulate portfolio weights and trades with configurable taker/maker fees, **2 bps assumed slippage**, and a **one-bar signal-to-execution delay** to reduce look-ahead bias.
5. Evaluate training/validation and an untouched final holdout; generate walk-forward results, 14-day rolling tournament windows, fee and slippage sensitivities, rebalance sensitivity, regime analysis, and component-removal tests.
6. Report **net returns** and risk statistics, including Sharpe, Sortino, Calmar, maximum drawdown, turnover, orders, exposure and trading-cost drag.

**Default assumed costs:** market/taker fee **0.10%**, maker fee **0.05%**, short-open **0.10%**, short-close **0.10%**, slippage **0.02% (2 bps)**. These are *model assumptions*, not a claim that all live fills pay exactly those amounts. Short funding/collateral and exchange-specific restrictions need separate validation.

**Why the tests matter:** A strategy can appear profitable by using future prices accidentally, selecting parameters after seeing the answers, ignoring fees, or extrapolating from a tiny dataset. We therefore distinguish *unit tests*, *synthetic tests*, *historical backtests*, and *forward/live observations*.

### Reproduction commands

Run from the repository root with Python **3.10+**:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pip install -e .
python -m pytest -q
python scripts/discover_universe.py
python scripts/download_data.py
python scripts/run_backtest.py
python scripts/run_full_research.py
```

For API preflight (reads account data but does not place orders):

```bash
cp .env.example .env  # add credentials LOCALLY; never commit this file
python scripts/preflight_competition.py
```

The live launcher is `python scripts/run_live.py` (`--once` for one cycle). `LIVE_TRADING=0` disables order sending; `LIVE_TRADING=1` allows real mock-competition orders when `ROOSTOO_ENV=competition` and `ROOSTOO_LIVE_TRADING_CONFIRM=YES`. **Do not enable live execution just to reproduce research.**

## 6. Scoring metrics and how to interpret them

For periodic portfolio returns `r_t`, with a consistently chosen per-period risk-free return `r_f`:

- **Sharpe:** `(mean(r_t − r_f) / std(r_t − r_f)) × sqrt(periods_per_year)`; rewards returns relative to overall fluctuations.
- **Sortino:** annualized excess mean return divided by downside deviation; focuses on harmful/downside fluctuations.
- **Maximum drawdown:** largest fall from a previous equity high, `min(NAV_t / running_max(NAV) − 1)`.
- **Calmar:** annualized return divided by the absolute maximum drawdown (undefined if the denominator is zero).
- **Competition ratio component:** `0.40 × Sortino + 0.30 × Sharpe + 0.30 × Calmar`, subject to the organizer's own calculation rules.

Short-window annualized ratios can be extremely unstable; **a few days of trades are insufficient to support strong conclusions**. We report the sample period, active days, assumptions and any undefined ratios alongside every score.

## 7. Code quality, safeguards, and operational behavior

- **Data:** Completed candles only; unavailable symbols are skipped, with a failure if fewer than two usable series remain.
- **Execution:** Live holdings and shorts are re-read from Roostoo; orders are planned against current positions, rounded down to exchange precision and checked against minimum order values.
- **Cadence:** A state file records the most recent rebalanced bar. It is written **before** sending orders to reduce accidental duplicate batches after restart. **Trade-off:** a crash mid-batch can leave the portfolio under-rebalanced; order-by-order reconciliation remains important.
- **Logging:** Planned orders and responses are appended to `logs/trade_ledger.jsonl`; the state file is `logs/state.json`. The running process should also have durable stdout/stderr logging.
- **Risk controls:** 30% absolute per-asset target cap, up to 1× gross target exposure, stress-based gross reduction, 5%-NAV minimum change threshold, and rank buffer. **These are design controls, not a guarantee that live balances can fund every planned order.**
- **Authentication:** Secrets belong in a local `.env` or protected server environment, never committed to Git. Rotate any key that has previously appeared in Git history or chat.
- **Operations:** The provided deployment scripts support running the bot on the organizer-supplied AWS instance. Monitor its process, last successful cycle, exchange order history, account NAV and active trading days.

**Known risks requiring explicit judge visibility:** Binance-vs-Roostoo price discrepancies; API failures; missing/stale market data; thin liquidity; fees and slippage; correlation spikes; short permissions and collateral; state drift after partial order batches; potentially non-atomic live execution; and limited live sample length.

## 8. Repository map and expected submission evidence

```text
config/default.yaml                # parameters and costs
config/universe.yaml               # research universe and listing dates
src/roostoo_quant/signals/         # ranking and market-stress features
src/roostoo_quant/portfolio/       # portfolio construction and risk helpers
src/roostoo_quant/execution/       # target-to-order planning and execution
src/roostoo_quant/roostoo/         # signed Roostoo API client
src/roostoo_quant/backtest/        # backtest and stress-analysis code
src/roostoo_quant/live/            # live trading loop and state
scripts/run_backtest.py            # standard backtest
scripts/run_full_research.py       # robustness and 14-day-window research
scripts/preflight_competition.py   # read-only API/account checks
tests/                             # unit tests
results/                           # include actual reports, not empty folders
logs/                              # operational logs (sanitize before sharing)
```

**Judges should be able to inspect:** (a) strategy configuration, (b) research code, (c) actual historical return/trade tables and dates, (d) robustness outputs, (e) forward/live trade logs and active days, (f) evidence of compliance, and (g) the exact commit that ran on AWS. If a file is excluded from Git due to size, provide a reproducible generation command and a compact summary.

## 9. Evidence and known limitations

### What we can document from the supplied project and team diagnostics

| Evidence | What it demonstrates | What it does **not** demonstrate |
|---|---|---|
| Python package installs and imports; unit tests included | Code organization and testable components | Profitable strategy or correct live execution |
| Synthetic software smoke test: **+15.94%**, Sharpe **2.72** | Backtest machinery can produce statistics and enforce test invariants | Real historical performance; this was **synthetic** |
| Real-data short-sample backtest previously reported: **−1.94%** on **14 July–1 August 2026**, with approximately 11.5 active days | One unfavorable short real-data diagnostic | Reliable multi-year evidence; result should be rerun from the submitted commit and archived inputs |
| Roostoo `preflight OK`, with ticker/universe reads | Server connectivity and authenticated account reads | Ability to place funded orders |
| Roostoo balance diagnostic: **USD Free = 0**, USD Lock = 0 (7 October) | Account appeared unfunded or unavailable for new orders at that moment | A valid funded competition account |
| Forced live-cycle output proposing a `UNI/USD` short, then skipping it for insufficient balance | Strategy and order-planning path reached live execution | A filled short or active trading day |
| Background Python process observed | Process was running at that moment | Continuous healthy operation or any filled trades |

**The reported +15.94% synthetic result must never be presented as live or historical-market P&L.** The earlier −1.94% result is conversation-reported, not independently rerun against the current AWS code in preparing this README. No current verified live Sharpe, Sortino, Calmar, final NAV, number of active days or filled-order count was available to this document's author. **Do not fill those fields with invented numbers.**

### Final evidence table — populate from actual AWS/competition exports

| Metric | Verified submission value | Source |
|---|---|---|
| Live start/end dates (UTC and HKT) | **Not supplied** | Roostoo order history |
| Initial / final competition NAV | **Not supplied** | Roostoo account/leaderboard |
| Net live return | **Not supplied** | NAV history |
| Live Sharpe / Sortino / Calmar | **Not supplied** | NAV history + documented method |
| Maximum live drawdown | **Not supplied** | NAV history |
| Active trading days | **Not supplied** | Filled-order timestamps |
| Filled, rejected, skipped orders | **Not supplied** | Roostoo order history + sanitized JSONL ledger |
| Real-data backtest period and metrics | **Needs reproducible current-commit export** | `results/` and run manifest |
| Walk-forward / holdout / 14-day-window results | **Needs reproducible current-commit export** | `results/full_research/` or equivalent |

### Remaining limitations / engineering improvements

1. **Cash-aware long/short funding:** Reserve USD for short collateral and fees *before* buying longs; recheck balances after each fill. The observed `insufficient balance` short skip is a genuine unresolved live limitation.
2. **Account funding:** Verify the correct competition credentials, account starting capital, and permissions with the organizer. An API connection alone does not establish available trading capital.
3. **Post-order verification:** Check order `Success`, filled quantity, status and updated balances; persist per-order state and reconcile on restart.
4. **Exact deployed-code audit:** AWS-side `client.py` was edited during integration; ensure those changes, plus any changes to `bot.py`, are committed to the **private** GitHub repository.
5. **Evidence upload:** Add actual results with dates, assumptions, logs and a fixed Git commit hash before submission.
6. **Live risk overlay:** Do not claim the research `risk_multiplier()` drawdown circuit breaker is active in the live loop unless wired in and tested.

## 10. Final submission checklist

- [ ] **Private** GitHub repository shared with every designated judge.
- [ ] This README committed and cross-checked against the **actual current code**.
- [ ] Latest AWS code changes committed (especially API signing and short handling).
- [ ] No `.env`, secrets, access tokens, passwords, or credentials anywhere in current files **or Git history**; exposed keys rotated.
- [ ] `python -m pytest -q` passes on the submission commit; save test output.
- [ ] Real-data backtest and 14-day rolling-window reports generated, dated and included.
- [ ] Walk-forward, holdout, fee/slippage and stress outputs included, with no cherry-picking.
- [ ] Forward/live account NAV, actual order history and active trading-day count included.
- [ ] Document short-collateral issue honestly, with evidence if fixed.
- [ ] Verify competition compliance, permitted instruments, trading cadence and any penalties.
- [ ] Submit [the official form](https://forms.gle/crws1EgNnLaaC9B39) **before 15 October 2026, 12:00 HKT**.

---

### Disclosure

This is a competition research and execution system, not a claim of guaranteed alpha. The strategy is motivated by momentum and breakout hypotheses, with explicit transaction-cost and market-stress controls. Its limitations, including observed funding/short-collateral problems and incomplete verified live performance evidence, are disclosed so the judges can distinguish **implemented features, tests, and real observed trading outcomes**.
