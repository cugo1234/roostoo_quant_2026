#!/usr/bin/env python3
"""Download Binance SPOT 4-hour Klines and test the unchanged Roostoo strategy.

Dates are UTC. Downloads continuous history from 2025-07-15 through
2026-07-15 00:00 UTC. Evaluates both 12 monthly 14-day portfolios
and 24 consecutive non-overlapping 14-day portfolios. No live trading/API credentials are used.

Run at repository root:
    python scripts/download_and_test_year.py
    python scripts/download_and_test_year.py --test-only
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import math
import sys
import time
import zipfile
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import requests

from roostoo_quant.backtest.engine import build_targets
from roostoo_quant.backtest.metrics import performance_metrics
from roostoo_quant.config import load_yaml
from roostoo_quant.data.binance import load_cached_symbol, panel_from_frames

SYMBOLS = ("BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT", "DOGEUSDT", "AVAXUSDT")
INTERVAL = "4h"
HISTORY_START = pd.Timestamp("2025-07-15", tz="UTC")
EVAL_START = pd.Timestamp("2025-08-01", tz="UTC")
EVAL_END = pd.Timestamp("2026-07-15", tz="UTC")  # exclusive end of last test
HISTORY_END = EVAL_END  # need the open of this bar for last 4h return
SOURCE = "https://data.binance.vision/data/spot/monthly/klines"
BARS_PER_DAY = 6
ANNUAL_BARS = 365 * BARS_PER_DAY


def months_inclusive(start: pd.Timestamp, end: pd.Timestamp):
    return pd.period_range(start.tz_localize(None).to_period("M"),
                           end.tz_localize(None).to_period("M"), freq="M")


def download_one(session: requests.Session, cache: Path, symbol: str, month: pd.Period):
    name = f"{symbol}-{INTERVAL}-{month.year:04d}-{month.month:02d}"
    target = cache / INTERVAL / symbol / (name + ".csv")
    if target.is_file() and target.stat().st_size > 100:
        print(f"SKIP {name}", flush=True)
        return target
    url = f"{SOURCE}/{symbol}/{INTERVAL}/{name}.zip"
    for attempt in range(4):
        try:
            r = session.get(url, timeout=45)
            if r.status_code == 404:
                raise FileNotFoundError(f"Binance archive not found: {url}")
            r.raise_for_status()
            with zipfile.ZipFile(io.BytesIO(r.content)) as z:
                csv_files = [x for x in z.namelist() if x.lower().endswith(".csv")]
                if len(csv_files) != 1:
                    raise ValueError(f"Unexpected archive contents: {url}")
                raw = z.read(csv_files[0])
            if len(raw) < 100:
                raise ValueError(f"Empty archive: {url}")
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(raw)
            print(f"OK   {name}", flush=True)
            return target
        except (requests.RequestException, zipfile.BadZipFile) as exc:
            if attempt == 3:
                raise RuntimeError(f"Download failed after 4 tries: {url}: {exc}") from exc
            time.sleep(1.5 * (attempt + 1))
    raise AssertionError("unreachable")


def download_all(cache: Path):
    with requests.Session() as session:
        session.headers["User-Agent"] = "RoostooResearchValidation/1.0"
        for symbol in SYMBOLS:
            for month in months_inclusive(HISTORY_START, HISTORY_END):
                download_one(session, cache, symbol, month)


def load_and_check(cache: Path):
    frames = {}
    expected = pd.date_range(HISTORY_START, HISTORY_END, freq="4h", tz="UTC")
    errors = []
    for sym in SYMBOLS:
        df = load_cached_symbol(cache, sym, INTERVAL,
                                str(HISTORY_START.date()), "2026-07-16")
        df = df[(df.timestamp >= HISTORY_START) & (df.timestamp <= HISTORY_END)]
        ix = pd.DatetimeIndex(df.timestamp)
        missing = expected.difference(ix)
        duplicates = int(ix.duplicated().sum())
        bad = int((df[["open", "high", "low", "close"]] <= 0).any(axis=1).sum())
        print(f"{sym}: {len(df)} candles; missing={len(missing)}; duplicates={duplicates}; bad_prices={bad}")
        if len(missing) or duplicates or bad:
            errors.append(f"{sym}: missing={len(missing)} (first: {list(missing[:3])}), "
                          f"duplicates={duplicates}, bad_prices={bad}")
        frames[sym] = df
    if errors:
        raise ValueError("Incomplete price history; no backtest produced:\n" + "\n".join(errors))
    fields = {f: panel_from_frames(frames, f).reindex(expected) for f in
              ("open", "high", "low", "close", "volume")}
    return fields


def periods(scheme: str):
    if scheme == "monthly":
        for i in range(12):
            month = EVAL_START + pd.DateOffset(months=i)
            yield month, month + pd.Timedelta(days=14)
    elif scheme == "consecutive":
        start = EVAL_START
        while start + pd.Timedelta(days=14) <= EVAL_END:
            yield start, start + pd.Timedelta(days=14)
            start += pd.Timedelta(days=14)
    else:
        raise ValueError(scheme)


def calculate_window(fields, targets, cfg, start, end):
    # Each window begins flat, but the opening trade is allowed to use the
    # previous 4-hour candle's fully completed signal. Entry fees are charged.
    index = fields["open"].index
    active = (index >= start) & (index < end)
    position_all = targets.shift(int(cfg["research"].get("signal_delay_bars", 1))).fillna(0.0)
    pos = position_all.loc[active].copy()
    if len(pos) != 14 * BARS_PER_DAY:
        raise ValueError(f"Expected 84 4-hour bars in {start.date()} window; found {len(pos)}")
    op = fields["open"]
    fwd = op.shift(-1) / op - 1
    forward = fwd.loc[pos.index]
    if not np.isfinite(forward.to_numpy()).all():
        raise ValueError(f"Missing next-bar open for window {start.date()}")
    gross = (pos * forward).sum(axis=1)
    changes = pos.diff()
    changes.iloc[0] = pos.iloc[0]  # fresh portfolio starts with no holdings
    turnover = changes.abs().sum(axis=1)
    fee = float(cfg["competition"]["taker_fee"])
    slippage = float(cfg["research"].get("slippage_bps", 0)) / 10000
    costs = turnover * (fee + slippage)
    net = gross - costs
    equity = (1 + net).cumprod()
    equity_with_start = pd.concat([pd.Series([1.0]), equity.reset_index(drop=True)], ignore_index=True)
    drawdown = equity_with_start / equity_with_start.cummax() - 1
    records = []
    for ts, row in changes.iterrows():
        for sym, d in row.items():
            if abs(float(d)) > 1e-10:
                records.append({"window_start": start.date().isoformat(),
                                "timestamp_utc": ts.isoformat(), "symbol": sym,
                                "change_weight": float(d),
                                "new_target_weight": float(pos.loc[ts, sym]),
                                "estimated_cost_fraction": abs(float(d)) * (fee + slippage)})
    m = performance_metrics(net, turnover, pos.abs().sum(axis=1), costs,
                            annual_periods=ANNUAL_BARS, trades=len(records))
    m["max_drawdown"] = float(drawdown.min())
    if np.isfinite(m.get("annualized_return", float("nan"))) and m["max_drawdown"] < 0:
        m["calmar"] = m["annualized_return"] / abs(m["max_drawdown"])
        s, sh = m.get("sortino", float("nan")), m.get("sharpe", float("nan"))
        m["competition_score"] = (0.4 * s + 0.3 * sh + 0.3 * m["calmar"]
                                   if all(np.isfinite(x) for x in (s, sh, m["calmar"])) else float("nan"))
    detail = pd.DataFrame({"timestamp_utc": pos.index, "gross_return": gross.to_numpy(),
                           "turnover": turnover.to_numpy(), "cost": costs.to_numpy(),
                           "net_return": net.to_numpy(), "equity": equity.to_numpy(),
                           "gross_exposure": pos.abs().sum(axis=1).to_numpy()})
    # A simple benchmark: buy BTC at the first bar open, pay entry fees, hold 14 days.
    btc = forward["BTCUSDT"].copy()
    btc.iloc[0] -= fee + slippage
    btc_return = float((1 + btc).prod() - 1)
    return m, detail, pos, records, btc_return


def write_outputs(fields, cfg, out: Path, scheme: str):
    out.mkdir(parents=True, exist_ok=True)
    targets, signals = build_targets(fields, cfg)
    rows, trade_rows, details, position_frames = [], [], [], []
    for start, end in periods(scheme):
        m, detail, pos, trades, btc_return = calculate_window(fields, targets, cfg, start, end)
        label = start.strftime("%Y-%m-%d")
        row = {"window": label, "start_utc": start.date().isoformat(),
               "end_exclusive_utc": end.date().isoformat(), "bars": len(detail),
               "btc_buy_hold_return": btc_return, "excess_vs_btc": m["total_return"] - btc_return,
               **m}
        rows.append(row)
        trade_rows.extend(trades)
        detail.insert(0, "window", label)
        details.append(detail)
        p = pos.reset_index().rename(columns={"index": "timestamp_utc"})
        p.insert(0, "window", label)
        position_frames.append(p)
        print(f"{label}: strategy={m['total_return']:+.2%}, BTC={btc_return:+.2%}, "
              f"trades={len(trades)}, drawdown={m['max_drawdown']:.2%}", flush=True)
    summary = pd.DataFrame(rows)
    summary.to_csv(out / "monthly_14day_results.csv", index=False)
    pd.concat(details, ignore_index=True).to_csv(out / "all_14day_equity_curves.csv", index=False)
    pd.concat(position_frames, ignore_index=True).to_csv(out / "all_14day_positions.csv", index=False)
    pd.DataFrame(trade_rows, columns=["window_start", "timestamp_utc", "symbol",
                                       "change_weight", "new_target_weight",
                                       "estimated_cost_fraction"]).to_csv(out / "all_14day_trade_changes.csv", index=False)
    finite = summary["total_return"].dropna()
    aggregate = {
        "number_of_nonoverlapping_windows": len(summary) if scheme == "consecutive" else None,
        "number_of_monthly_windows": len(summary) if scheme == "monthly" else None,
        "scheme": scheme,
        "window_length_days": 14,
        "average_14day_return": float(finite.mean()),
        "median_14day_return": float(finite.median()),
        "fraction_positive": float((finite > 0).mean()),
        "worst_14day_return": float(finite.min()),
        "best_14day_return": float(finite.max()),
        "average_btc_buy_hold_return": float(summary["btc_buy_hold_return"].mean()),
        "windows_beating_btc": int((summary["excess_vs_btc"] > 0).sum()),
        "fee_per_turnover": float(cfg["competition"]["taker_fee"]),
        "slippage_per_turnover": float(cfg["research"].get("slippage_bps", 0)) / 10000,
        "data_type": "Binance spot monthly archived 4h OHLCV",
        "symbols": list(SYMBOLS),
        "history_start_utc": str(HISTORY_START),
        "history_end_utc_inclusive": str(HISTORY_END),
        "strategy_source": "roostoo_quant.backtest.engine.build_targets, unchanged",
        "method": "Signals from completed bar; next open execution; independent initial cash each window; no end liquidation fee",
        "note": "These are historical simulations, not live or out-of-sample proof. Parameters were not optimized here.",
    }
    (out / "summary.json").write_text(json.dumps(aggregate, indent=2))
    lines = ["# Roostoo strategy: historical 14-day tests (" + scheme + ")", "",
             "**Source:** Binance spot 4-hour OHLCV, July 15 2025 to July 15 2026 UTC.",
             "**Strategy:** Original archived Roostoo portfolio scoring/weights (unchanged).",
             "**Trading simulation:** 4-hour close signals, next-open trades, taker fee and slippage charged per traded dollar.",
             "**Test windows:** " + ("1st–14th of each month (12 windows)" if scheme == "monthly" else "consecutive non-overlapping 14-day windows (24 windows)") + ". Each starts flat with $100,000.",
             "**Comparison:** BTC buy-and-hold over the same window (initial entry cost included).", "",
             "## Results", "",
             "| Window | Strategy | BTC hold | Sharpe* | Sortino* | Max drawdown | Orders |",
             "|---|---:|---:|---:|---:|---:|---:|"]
    for r in rows:
        def num(k):
            v = r.get(k, float("nan"))
            return f"{v:.2f}" if np.isfinite(v) else "N/A"
        lines.append(f"| {r['window']} | {r['total_return']:+.2%} | {r['btc_buy_hold_return']:+.2%} | "
                     f"{num('sharpe')} | {num('sortino')} | {r['max_drawdown']:.2%} | {int(r['order_count'])} |")
    lines += ["", "## Summary", "",
              f"- Average 14-day return: **{aggregate['average_14day_return']:+.2%}**",
              f"- Median 14-day return: **{aggregate['median_14day_return']:+.2%}**",
              f"- Positive windows: **{int((finite > 0).sum())}/{len(rows)}**",
              f"- Worst / best window: **{aggregate['worst_14day_return']:+.2%} / {aggregate['best_14day_return']:+.2%}**",
              f"- Windows outperforming BTC: **{aggregate['windows_beating_btc']}/{len(rows)}**", "",
              "## Methodological limits", "",
              "- *Sharpe and Sortino are annualized from only 14 days per window and can be unstable; do not compare directly with live competition scores.*",
              "- This uses historical Binance spot data, not actual Roostoo fills, bid/ask, or collateral accounting.",
              "- Trading fees/slippage are modeled, not observed. Short collateral and exchange minimums are not simulated exactly.",
              "- Windows do not overlap within this report, but share market history and are not statistically independent in the strict sense.",
              "- These months were specified in advance. No parameters are tuned in this script; historical results do not guarantee future performance.",
              "- A production comparison must verify that the AWS live strategy code and configuration match this archived strategy.",
              "- The initial warm-up starts July 15, 2025. The final window is marked to the July 15, 2026 opening price; no forced liquidation fee is included.", ""]
    (out / "JUDGE_REPORT.md").write_text("\n".join(lines))
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        fig, ax = plt.subplots(figsize=(11, 5.5))
        xs = np.arange(len(summary))
        ax.bar(xs - .2, 100 * summary["total_return"], width=.4, label="Strategy")
        ax.bar(xs + .2, 100 * summary["btc_buy_hold_return"], width=.4, label="BTC buy-and-hold")
        ax.set_xticks(xs, summary["window"], rotation=45, ha="right")
        ax.set_ylabel("14-day return (%)")
        ax.set_title("Roostoo strategy versus BTC: historical 14-day windows (" + scheme + ")")
        ax.axhline(0, color="black", linewidth=.8)
        ax.legend()
        fig.tight_layout()
        fig.savefig(out / "monthly_14day_comparison.png", dpi=180)
        plt.close(fig)
    except ImportError:
        print("matplotlib missing: skipped optional chart")
    print("\nSAVED RESULTS TO:", out.resolve())
    print(json.dumps(aggregate, indent=2))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--download-only", action="store_true")
    p.add_argument("--test-only", action="store_true")
    p.add_argument("--cache", default="data/binance")
    p.add_argument("--out", default="results/aug2025_jul2026_12windows")
    p.add_argument("--config", default="config/default.yaml")
    args = p.parse_args()
    if args.download_only and args.test_only:
        p.error("Choose only one of --download-only and --test-only")
    if not args.test_only:
        download_all(Path(args.cache))
    if args.download_only:
        print("Download complete. Run with --test-only to calculate results.")
        return
    cfg = load_yaml(args.config)
    if cfg["research"]["interval"] != INTERVAL:
        raise ValueError("The strategy config must use 4h bars")
    fields = load_and_check(Path(args.cache))
    write_outputs(fields, cfg, Path(args.out) / "consecutive_24_windows", "consecutive")
    write_outputs(fields, cfg, Path(args.out) / "monthly_12_windows", "monthly")


if __name__ == "__main__":
    main()
