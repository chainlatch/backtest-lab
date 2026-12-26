"""Long-only Donchian breakout backtester with next-open execution and costs."""
from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Iterable, Sequence

from .data import Candle, fmt_date


@dataclass
class Trade:
    entry_date: str
    exit_date: str
    entry_price: float
    exit_price: float
    bars_held: int
    gross_return_pct: float
    net_return_pct: float
    pnl_usd: float


@dataclass
class BacktestResult:
    equity: list[float]
    benchmark: list[float]
    dates: list[int]
    trades: list[Trade]
    params: dict


def donchian_signals(candles: Sequence[Candle], entry_n: int, exit_n: int) -> list[int]:
    """Return a per-candle action for the NEXT open: 1 = enter, -1 = exit, 0 = hold.

    A breakout is confirmed only on the close of candle i, using the highest high of
    the prior `entry_n` candles (excluding candle i). Execution therefore happens on
    candle i+1's open, which prevents look-ahead bias.
    """
    if entry_n < 2 or exit_n < 2:
        raise ValueError("entry_n and exit_n must be >= 2")
    if exit_n >= entry_n:
        raise ValueError("exit_n must be smaller than entry_n")
    actions = [0] * len(candles)
    highs = [c.high for c in candles]
    lows = [c.low for c in candles]
    for i in range(entry_n, len(candles) - 1):
        prior_high = max(highs[i - entry_n : i])
        prior_low = min(lows[i - exit_n : i])
        if candles[i].close > prior_high:
            actions[i] = 1
        elif candles[i].close < prior_low:
            actions[i] = -1
    return actions


def run_donchian_backtest(candles: Sequence[Candle], *, entry_n: int = 20, exit_n: int = 10, cost_bps: float = 10.0, initial_capital: float = 10_000.0) -> BacktestResult:
    """Simulate a long-only Donchian breakout strategy.

    - Entries/exits fill at the NEXT candle's open after a signal is confirmed at close.
    - cost_bps is charged on every entry and every exit (10 bps = 0.10%).
    - While in a position, 100% of equity is allocated; no leverage, no shorting.
    - Trade PnL is reported in USD on `initial_capital` compounded over closed trades.
    """
    if len(candles) < max(entry_n, exit_n) + 3:
        raise ValueError("Not enough candles for the selected lookbacks")
    cost = cost_bps / 10_000.0
    signals = donchian_signals(candles, entry_n, exit_n)

    cash = initial_capital
    units = 0.0
    in_pos = False
    entry_idx = -1
    entry_price = 0.0
    entry_equity = initial_capital
    equity: list[float] = []
    benchmark: list[float] = []
    trades: list[Trade] = []
    base_close = candles[0].close

    for i, c in enumerate(candles):
        action = signals[i - 1] if i > 0 else 0  # signal from yesterday's close, executed at today's open
        if action == 1 and not in_pos:
            # buy at today's open, all-in, paying cost
            units = (cash * (1.0 - cost)) / c.open
            cash = 0.0
            in_pos = True
            entry_idx = i
            entry_price = c.open
            entry_equity = initial_capital if not trades else equity[-1] if equity else initial_capital
        elif action == -1 and in_pos:
            # sell at today's open, paying cost
            gross_proceeds = units * c.open
            cash = gross_proceeds * (1.0 - cost)
            net_ret = cash / entry_equity - 1.0
            gross_ret = c.open / entry_price - 1.0
            trades.append(
                Trade(
                    entry_date=fmt_date(candles[entry_idx].time),
                    exit_date=fmt_date(c.time),
                    entry_price=round(entry_price, 2),
                    exit_price=round(c.open, 2),
                    bars_held=i - entry_idx,
                    gross_return_pct=round(gross_ret * 100, 2),
                    net_return_pct=round(net_ret * 100, 2),
                    pnl_usd=round(cash - entry_equity, 2),
                )
            )
            units = 0.0
            in_pos = False

        mark = cash if not in_pos else units * c.close
        equity.append(round(mark, 2))
        benchmark.append(round(initial_capital * c.close / base_close, 2))

    # Force-close an open trade at the final close for clean reporting
    if in_pos:
        last = candles[-1]
        cash = units * last.close * (1.0 - cost)
        net_ret = cash / entry_equity - 1.0
        trades.append(
            Trade(
                entry_date=fmt_date(candles[entry_idx].time),
                exit_date=fmt_date(last.time),
                entry_price=round(entry_price, 2),
                exit_price=round(last.close, 2),
                bars_held=len(candles) - 1 - entry_idx,
                gross_return_pct=round((last.close / entry_price - 1.0) * 100, 2),
                net_return_pct=round(net_ret * 100, 2),
                pnl_usd=round(cash - entry_equity, 2),
            )
        )
        equity[-1] = round(cash, 2)
        in_pos = False

    return BacktestResult(
        equity=equity,
        benchmark=benchmark,
        dates=[c.time for c in candles],
        trades=trades,
        params={"entry_n": entry_n, "exit_n": exit_n, "cost_bps": cost_bps, "initial_capital": initial_capital},
    )


def trades_to_rows(trades: Iterable[Trade]) -> list[dict]:
    return [asdict(t) for t in trades]
