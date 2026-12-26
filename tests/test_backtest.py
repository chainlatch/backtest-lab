from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backtest_lab.data import Candle, DataError, parse_kraken_ohlc  # noqa: E402
from backtest_lab.metrics import compute_performance, max_drawdown, summarise  # noqa: E402
from backtest_lab.report import export_csvs, write_html_report  # noqa: E402
from backtest_lab.strategy import donchian_signals, run_donchian_backtest  # noqa: E402

DAY = 86_400


def make_candles(rows):
    return [Candle(1_700_000_000 + i * DAY, o, h, l, c, 100.0) for i, (o, h, l, c) in enumerate(rows)]


ROWS = [
    (10.0, 10.5, 9.5, 10.0),
    (10.0, 10.8, 9.7, 10.2),
    (10.2, 10.9, 10.0, 10.5),
    (10.5, 11.6, 10.0, 11.5),
    (11.6, 12.0, 11.4, 11.8),
    (11.7, 11.8, 9.4, 9.5),
    (9.4, 9.6, 9.2, 9.3),
]


def test_donchian_signals_use_prior_window_only():
    candles = make_candles(ROWS)
    actions = donchian_signals(candles, 3, 2)
    assert actions[:3] == [0, 0, 0]
    assert actions[3] == 1  # 11.5 closes above the prior 3-day high of 10.9
    assert actions[5] == -1  # 9.5 closes below the prior 2-day low of 10.0
    assert actions[-1] == 0  # never emits an action on the final candle


def test_donchian_rejects_bad_parameters():
    candles = make_candles(ROWS)
    with pytest.raises(ValueError):
        donchian_signals(candles, 5, 5)
    with pytest.raises(ValueError):
        run_donchian_backtest(candles[:3], entry_n=3, exit_n=2)


def test_round_trip_trade_costs_and_next_open_execution():
    candles = make_candles(ROWS)
    res = run_donchian_backtest(candles, entry_n=3, exit_n=2, cost_bps=10, initial_capital=10_000)
    assert len(res.trades) == 1
    t = res.trades[0]
    assert t.entry_price == 11.6  # next candle's open, not the signal candle's close
    assert t.exit_price == 9.4
    assert t.bars_held == 2
    assert t.gross_return_pct == pytest.approx(-18.97, abs=0.01)
    assert t.net_return_pct < t.gross_return_pct
    assert res.equity[-1] == pytest.approx(10_000 * 0.999 * (9.4 / 11.6) * 0.999, abs=0.02)
    assert res.params["cost_bps"] == 10


def test_zero_cost_trade_matches_gross_return():
    candles = make_candles(ROWS)
    res = run_donchian_backtest(candles, entry_n=3, exit_n=2, cost_bps=0, initial_capital=10_000)
    t = res.trades[0]
    assert t.net_return_pct == pytest.approx(t.gross_return_pct, abs=0.01)
    assert res.equity[-1] == pytest.approx(10_000 * 9.4 / 11.6, abs=0.02)


def test_metrics_and_summary():
    assert max_drawdown([100, 120, 90, 150]) == pytest.approx(-0.25)
    perf = compute_performance([10_000, 10_200, 9_800, 11_000], [], 365, initial_capital=10_000)
    assert perf.total_return_pct == 10.0
    assert perf.cagr_pct == pytest.approx(10.0)
    assert perf.max_drawdown_pct == pytest.approx(-3.92, abs=0.01)
    assert perf.trades == 0 and perf.win_rate_pct is None

    res = run_donchian_backtest(make_candles(ROWS), entry_n=3, exit_n=2, cost_bps=10)
    summary = summarise(res, len(ROWS))
    assert summary["strategy"]["trades"] == 1
    assert summary["strategy"]["win_rate_pct"] == 0.0
    assert summary["benchmark"]["total_return_pct"] == -7.0
    assert summary["strategy"]["exposure_pct"] == pytest.approx(28.6, abs=0.1)


def test_parse_kraken_ohlc_cleans_and_dedupes():
    payload = {"error": [], "result": {"XXBTZUSD": [
        [1_700_000_000, "10", "11", "9", "10.5", "10.4", "123.4", 10],
        [1_700_000_000, "10", "11", "9", "10.6", "10.4", "124.0", 11],  # duplicate timestamp
        [1_700_086_400, "10.5", "12", "10", "11.5", "11", "200", 20],
        [1_700_172_800, "bad", "1", "1", "1", "1", "1", 1],
    ], "last": 1}}
    candles = parse_kraken_ohlc(payload, "XBTUSD", min_candles=2)
    assert len(candles) == 2
    assert candles[0].close == 10.6
    with pytest.raises(DataError):
        parse_kraken_ohlc({"error": ["EQuery:Unknown asset pair"]}, "NOPE")


def test_exports(tmp_path):
    candles = make_candles(ROWS)
    res = run_donchian_backtest(candles, entry_n=3, exit_n=2, cost_bps=10)
    summary = summarise(res, len(ROWS))
    trades_path, curve_path = export_csvs(res, candles, tmp_path)
    report_path = write_html_report(res, candles, summary, tmp_path, pair_label="TEST / USD")
    assert trades_path.exists() and curve_path.exists() and report_path.exists()
    trades_text = trades_path.read_text(encoding="utf-8-sig")
    assert "entry_date,exit_date" in trades_text and "bars_held" in trades_text
    assert curve_path.read_text(encoding="utf-8-sig").splitlines()[0] == "date,strategy_equity_usd,buy_hold_equity_usd,drawdown_pct"
    doc = report_path.read_text(encoding="utf-8")
    assert "TEST / USD" in doc and "Drawdown" in doc and "Buy &amp; hold" in doc and "Methodology" in doc
    assert "No closed trades" not in doc
