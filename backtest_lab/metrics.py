"""Performance metrics for backtests (crypto convention: 365 trading days)."""
from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from statistics import mean, pstdev
from typing import Sequence

from .strategy import BacktestResult, Trade


@dataclass
class Performance:
    total_return_pct: float
    cagr_pct: float | None
    annual_volatility_pct: float | None
    sharpe: float | None
    max_drawdown_pct: float
    calmar: float | None
    final_equity: float
    days: int
    trades: int
    win_rate_pct: float | None
    profit_factor: float | None
    avg_trade_pct: float | None
    avg_bars_held: float | None
    exposure_pct: float | None


def max_drawdown(equity: Sequence[float]) -> float:
    peak = -math.inf
    worst = 0.0
    for value in equity:
        peak = max(peak, value)
        if peak > 0:
            dd = value / peak - 1.0
            worst = min(worst, dd)
    return worst


def daily_returns(equity: Sequence[float]) -> list[float]:
    return [equity[i] / equity[i - 1] - 1.0 for i in range(1, len(equity)) if equity[i - 1] > 0]


def compute_performance(equity: Sequence[float], trades: Sequence[Trade], days: int, *, initial_capital: float) -> Performance:
    if len(equity) < 2:
        raise ValueError("Need at least two equity points")
    final = equity[-1]
    total_ret = final / initial_capital - 1.0
    years = max(days, 1) / 365.0
    cagr = (final / initial_capital) ** (1.0 / years) - 1.0 if final > 0 and years > 0 else None
    rets = daily_returns(equity)
    vol = pstdev(rets) * math.sqrt(365) if len(rets) > 1 else None
    sharpe = (mean(rets) / pstdev(rets) * math.sqrt(365)) if len(rets) > 1 and pstdev(rets) > 0 else None
    mdd = max_drawdown(equity)
    calmar = (cagr / abs(mdd)) if cagr is not None and mdd < 0 else None
    wins = [t for t in trades if t.net_return_pct > 0]
    losses = [t for t in trades if t.net_return_pct <= 0]
    gross_profit = sum(t.pnl_usd for t in wins)
    gross_loss = -sum(t.pnl_usd for t in losses)
    pf = (gross_profit / gross_loss) if gross_loss > 0 else (None if not wins else float("inf"))
    exposure = sum(t.bars_held for t in trades) / max(days, 1) * 100.0 if trades else 0.0
    return Performance(
        total_return_pct=round(total_ret * 100, 2),
        cagr_pct=round(cagr * 100, 2) if cagr is not None else None,
        annual_volatility_pct=round(vol * 100, 2) if vol is not None else None,
        sharpe=round(sharpe, 2) if sharpe is not None else None,
        max_drawdown_pct=round(mdd * 100, 2),
        calmar=round(calmar, 2) if calmar is not None else None,
        final_equity=round(final, 2),
        days=days,
        trades=len(trades),
        win_rate_pct=round(len(wins) / len(trades) * 100, 1) if trades else None,
        profit_factor=round(pf, 2) if pf is not None and math.isfinite(pf) else pf,
        avg_trade_pct=round(mean(t.net_return_pct for t in trades), 2) if trades else None,
        avg_bars_held=round(mean(t.bars_held for t in trades), 1) if trades else None,
        exposure_pct=round(exposure, 1),
    )


def buy_and_hold_performance(benchmark: Sequence[float], candlestick_days: int, *, initial_capital: float) -> Performance:
    return compute_performance(benchmark, [], candlestick_days, initial_capital=initial_capital)


def summarise(result: BacktestResult, candlestick_days: int) -> dict:
    initial = result.params["initial_capital"]
    strat = compute_performance(result.equity, result.trades, candlestick_days, initial_capital=initial)
    bench = buy_and_hold_performance(result.benchmark, candlestick_days, initial_capital=initial)
    return {"strategy": asdict(strat), "benchmark": asdict(bench), "params": result.params}
