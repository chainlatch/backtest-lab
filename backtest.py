#!/usr/bin/env python3
"""Chainlatch Backtest Lab — Donchian breakout backtest on Kraken daily candles.

Example:
    python backtest.py --pair XBTUSD --entry 20 --exit 10 --cost-bps 10 --out sample_output
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from backtest_lab.data import DataError, fetch_kraken_ohlc, fmt_date
from backtest_lab.metrics import summarise
from backtest_lab.report import export_csvs, write_html_report
from backtest_lab.strategy import run_donchian_backtest

PAIR_LABELS = {"XBTUSD": "BTC / USD", "ETHUSD": "ETH / USD", "SOLUSD": "SOL / USD"}


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Backtest a Donchian breakout strategy on Kraken daily candles.")
    p.add_argument("--pair", default="XBTUSD", help="Kraken pair, e.g. XBTUSD, ETHUSD, SOLUSD")
    p.add_argument("--entry", type=int, default=20, help="Entry lookback in days (default 20)")
    p.add_argument("--exit", dest="exit_n", type=int, default=10, help="Exit lookback in days (default 10)")
    p.add_argument("--cost-bps", type=float, default=10.0, help="Cost per side in basis points (default 10)")
    p.add_argument("--capital", type=float, default=10_000.0, help="Initial capital in USD (default 10000)")
    p.add_argument("--out", default="sample_output", help="Output directory")
    return p.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.entry <= args.exit_n or args.exit_n < 2:
        print("error: --entry must be greater than --exit, and --exit must be >= 2", file=sys.stderr)
        return 2
    if args.cost_bps < 0 or args.capital <= 0:
        print("error: --cost-bps must be >= 0 and --capital > 0", file=sys.stderr)
        return 2
    try:
        candles = fetch_kraken_ohlc(args.pair)
    except (DataError, Exception) as exc:
        print(f"error: could not load market data: {exc}", file=sys.stderr)
        return 1
    try:
        result = run_donchian_backtest(candles, entry_n=args.entry, exit_n=args.exit_n, cost_bps=args.cost_bps, initial_capital=args.capital)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    summary = summarise(result, len(candles))
    out_dir = Path(args.out)
    trades_path, curve_path = export_csvs(result, candles, out_dir)
    label = PAIR_LABELS.get(args.pair.upper(), args.pair.upper())
    report_path = write_html_report(result, candles, summary, out_dir, pair_label=label, title="Donchian Breakout")
    (out_dir / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")

    s, b = summary["strategy"], summary["benchmark"]
    print(f"{label} | {fmt_date(candles[0].time)} -> {fmt_date(candles[-1].time)} | {len(candles)} candles")
    print(f"Strategy: total {s['total_return_pct']:+.2f}% | CAGR {s['cagr_pct']:+.2f}% | max DD {s['max_drawdown_pct']:.2f}% | Sharpe {s['sharpe']} | trades {s['trades']} | win rate {s['win_rate_pct']}%")
    print(f"Buy&Hold: total {b['total_return_pct']:+.2f}% | CAGR {b['cagr_pct']:+.2f}% | max DD {b['max_drawdown_pct']:.2f}% | Sharpe {b['sharpe']}")
    for path in (report_path, trades_path, curve_path, out_dir / "summary.json"):
        print(f"Wrote {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
