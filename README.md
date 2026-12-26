# Chainlatch Backtest Lab

A transparent, reproducible backtester for a long-only Donchian breakout strategy on Kraken daily candles, with a self-contained HTML report.

**Sample report:** `sample_output/report.html` · **Preview:** `assets/preview.png`

## Sample result (ETH/USD, 40/20, 2025-01-05 → 2026-12-26)

| Metric | Strategy | Buy & hold |
|---|---:|---:|
| Total return | **+61.94%** | −56.89% |
| CAGR | +27.64% | −34.68% |
| Max drawdown | −26.80% | −72.50% |
| Sharpe | 0.84 | −0.27 |
| Closed trades | 4 | — |
| Win rate | 75.0% | — |

*Historical simulation on one asset with fixed illustrative parameters and 10 bps cost per side. Past performance does not predict future results; this is not investment advice.*

## Methodology

- **Data:** Kraken public OHLC API, daily candles (UTC); duplicates and malformed candles dropped.
- **Entry:** close breaks above the highest high of the previous `entry_n` candles → buy at the **next** candle's open.
- **Exit:** close breaks below the lowest low of the previous `exit_n` candles → sell at the next candle's open.
- **Costs:** `cost_bps` charged on every entry and exit; 100% allocation, no leverage, no shorting.
- **Metrics:** 365-day annualisation; Sharpe from daily returns with 0% risk-free rate; max drawdown on daily equity closes; profit factor, average trade, exposure, CAGR/Calmar.
- **Open positions** at the end are marked to the final close and closed for reporting.

## Usage

```powershell
python -m pip install -r requirements.txt
python backtest.py --pair ETHUSD --entry 40 --exit 20 --cost-bps 10 --out sample_output
python backtest.py --pair XBTUSD --entry 20 --exit 10 --out btc_20_10
```

Outputs: `report.html` (KPI cards, SVG equity & drawdown charts, trade log, strategy vs buy & hold table, methodology), `trades.csv`, `equity_curve.csv`, `summary.json`.

## Tests

```powershell
python -m pytest -q
```

7 tests cover signal window (no look-ahead), next-open execution, fee impact, trade accounting, metrics, Kraken payload cleaning, and HTML/CSV exports.

## Notes for clients

- Custom work can add: your strategy rules, multiple assets, parameter sweeps, walk-forward splits, funding costs, Telegram/email summaries or Pine Script → Python conversion.
- Reports always state assumptions and never promise profits.
