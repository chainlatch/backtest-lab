"""HTML report and CSV export for Chainlatch Backtest Lab."""
from __future__ import annotations

import csv
import html
import math
from pathlib import Path
from typing import Any, Sequence

from .data import Candle, fmt_date
from .metrics import daily_returns
from .strategy import BacktestResult, Trade, trades_to_rows


def _fmt_money(v: float | None) -> str:
    if v is None:
        return "—"
    return f"${v:,.0f}" if abs(v) >= 1000 else f"${v:,.2f}"


def _fmt_pct(v: float | None, *, signed: bool = True) -> str:
    if v is None:
        return "—"
    return f"{v:+.2f}%" if signed else f"{v:.2f}%"


def _fmt_num(v: float | None, digits: int = 2) -> str:
    if v is None:
        return "—"
    if isinstance(v, float) and math.isinf(v):
        return "∞"
    return f"{v:,.{digits}f}"


def _nice_bounds(values: Sequence[float], pad_ratio: float = 0.06) -> tuple[float, float]:
    lo, hi = min(values), max(values)
    if hi == lo:
        hi = lo + 1.0
    pad = (hi - lo) * pad_ratio
    return lo - pad, hi + pad


def _grid_y(lo: float, hi: float, ticks: int = 5) -> list[float]:
    return [lo + (hi - lo) * i / (ticks - 1) for i in range(ticks)]


def _line_chart_svg(dates: Sequence[int], series: list[tuple[str, Sequence[float], str, str]], *, width: int = 1120, height: int = 360) -> str:
    left, right, top, bottom = 66, 20, 22, 36
    plot_w, plot_h = width - left - right, height - top - bottom
    all_values = [v for _, vals, _, _ in series for v in vals]
    lo, hi = _nice_bounds(all_values, 0.08)
    n = max(len(dates) - 1, 1)

    def x_at(i: int) -> float:
        return left + plot_w * i / n

    def y_at(v: float) -> float:
        return top + plot_h * (1 - (v - lo) / (hi - lo))

    parts = [f'<svg viewBox="0 0 {width} {height}" width="100%" role="img" aria-label="Equity curve">']
    parts.append('<defs><linearGradient id="eqfill" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="#19C79F" stop-opacity="0.22"/><stop offset="100%" stop-color="#19C79F" stop-opacity="0"/></linearGradient></defs>')
    for gy in _grid_y(lo, hi, 5):
        y = y_at(gy)
        parts.append(f'<line x1="{left}" y1="{y:.1f}" x2="{width-right}" y2="{y:.1f}" stroke="#E4ECEF" stroke-width="1"/>')
        parts.append(f'<text x="{left-10}" y="{y+4:.1f}" text-anchor="end" font-size="11" fill="#6B7C8C" font-family="Segoe UI, Arial, sans-serif">{_fmt_money(gy)}</text>')
    tick_idx = sorted(set([0, n // 4, n // 2, (3 * n) // 4, n]))
    for idx in tick_idx:
        x = x_at(idx)
        anchor = "start" if idx == 0 else ("end" if idx == n else "middle")
        parts.append(f'<text x="{x:.1f}" y="{height-10}" text-anchor="{anchor}" font-size="11" fill="#6B7C8C" font-family="Segoe UI, Arial, sans-serif">{fmt_date(dates[idx])}</text>')
    # benchmark first, then strategy + area
    for idx, (label, vals, color, dash) in enumerate(series):
        pts = " ".join(f"{x_at(i):.1f},{y_at(v):.1f}" for i, v in enumerate(vals))
        if idx == len(series) - 1:
            area = f"{left},{top+plot_h} " + pts + f" {x_at(len(vals)-1):.1f},{top+plot_h}"
            parts.append(f'<polygon points="{area}" fill="url(#eqfill)"/>')
        dash_attr = f' stroke-dasharray="{dash}"' if dash else ""
        parts.append(f'<polyline points="{pts}" fill="none" stroke="{color}" stroke-width="{2.8 if idx == len(series)-1 else 1.9}" stroke-linejoin="round" stroke-linecap="round"{dash_attr}/>')
    parts.append("</svg>")
    return "".join(parts)


def _drawdown_svg(dates: Sequence[int], equity: Sequence[float], *, width: int = 1120, height: int = 150) -> str:
    left, right, top, bottom = 66, 20, 14, 30
    plot_w, plot_h = width - left - right, height - top - bottom
    peak = -math.inf
    dd: list[float] = []
    for v in equity:
        peak = max(peak, v)
        dd.append((v / peak - 1.0) * 100.0 if peak > 0 else 0.0)
    lo = min(dd + [-1.0])
    hi = 0.0
    n = max(len(dates) - 1, 1)

    def x_at(i: int) -> float:
        return left + plot_w * i / n

    def y_at(v: float) -> float:
        return top + plot_h * (1 - (v - lo) / (hi - lo))

    parts = [f'<svg viewBox="0 0 {width} {height}" width="100%" role="img" aria-label="Drawdown chart">']
    for gy in [hi, lo / 2, lo]:
        y = y_at(gy)
        parts.append(f'<line x1="{left}" y1="{y:.1f}" x2="{width-right}" y2="{y:.1f}" stroke="#E4ECEF" stroke-width="1"/>')
        parts.append(f'<text x="{left-10}" y="{y+4:.1f}" text-anchor="end" font-size="11" fill="#6B7C8C" font-family="Segoe UI, Arial, sans-serif">{gy:.1f}%</text>')
    pts = " ".join(f"{x_at(i):.1f},{y_at(v):.1f}" for i, v in enumerate(dd))
    area = f"{left},{y_at(0):.1f} " + pts + f" {x_at(len(dd)-1):.1f},{y_at(0):.1f}"
    parts.append(f'<polygon points="{area}" fill="#EF4444" fill-opacity="0.16"/>')
    parts.append(f'<polyline points="{pts}" fill="none" stroke="#DC5A5A" stroke-width="1.8" stroke-linejoin="round"/>')
    parts.append(f'<text x="{width-right}" y="{height-8}" text-anchor="end" font-size="11" fill="#6B7C8C" font-family="Segoe UI, Arial, sans-serif">Worst drawdown: {min(dd):.2f}%</text>')
    parts.append("</svg>")
    return "".join(parts)


def export_csvs(result: BacktestResult, candles: Sequence[Candle], out_dir: str | Path) -> tuple[Path, Path]:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    trades_path = out_dir / "trades.csv"
    with trades_path.open("w", newline="", encoding="utf-8-sig") as fh:
        fields = ["entry_date", "exit_date", "entry_price", "exit_price", "bars_held", "gross_return_pct", "net_return_pct", "pnl_usd"]
        writer = csv.DictWriter(fh, fieldnames=fields)
        writer.writeheader()
        for row in trades_to_rows(result.trades):
            writer.writerow(row)
    curve_path = out_dir / "equity_curve.csv"
    peak = -math.inf
    with curve_path.open("w", newline="", encoding="utf-8-sig") as fh:
        writer = csv.writer(fh)
        writer.writerow(["date", "strategy_equity_usd", "buy_hold_equity_usd", "drawdown_pct"])
        for i, ts in enumerate(result.dates):
            peak = max(peak, result.equity[i])
            dd = (result.equity[i] / peak - 1.0) * 100.0 if peak > 0 else 0.0
            writer.writerow([fmt_date(ts), f"{result.equity[i]:.2f}", f"{result.benchmark[i]:.2f}", f"{dd:.2f}"])
    return trades_path, curve_path


def _trade_rows_html(trades: Sequence[Trade], limit: int = 40) -> str:
    rows = []
    for t in list(reversed(trades))[:limit]:
        cls = "pos" if t.net_return_pct > 0 else "neg"
        rows.append(
            "<tr>"
            f"<td>{html.escape(t.entry_date)}</td>"
            f"<td>{html.escape(t.exit_date)}</td>"
            f"<td class='num'>${t.entry_price:,.2f}</td>"
            f"<td class='num'>${t.exit_price:,.2f}</td>"
            f"<td class='num'>{t.bars_held}</td>"
            f"<td class='num'>{t.gross_return_pct:+.2f}%</td>"
            f"<td class='num {cls}'>{t.net_return_pct:+.2f}%</td>"
            f"<td class='num {cls}'>{'+' if t.pnl_usd >= 0 else '-'}${abs(t.pnl_usd):,.2f}</td>"
            "</tr>"
        )
    return "".join(rows)


def _metric_card(label: str, value: str, sub: str = "", accent: str = "") -> str:
    return f'<div class="kpi {accent}"><div class="kpi-lab">{html.escape(label)}</div><div class="kpi-val">{value}</div><div class="kpi-sub">{sub}</div></div>'


def write_html_report(result: BacktestResult, candles: Sequence[Candle], summary: dict[str, Any], out_dir: str | Path, *, pair_label: str = "BTC / USD", title: str = "Donchian Breakout") -> Path:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    s, b, p = summary["strategy"], summary["benchmark"], summary["params"]
    dates = result.dates
    start, end = fmt_date(dates[0]), fmt_date(dates[-1])
    equity_svg = _line_chart_svg(dates, [("Buy & hold", result.benchmark, "#7C8DA0", "6 6"), (title, result.equity, "#10B981", "")])
    dd_svg = _drawdown_svg(dates, result.equity)

    def cmp_row(label: str, sv: str, bv: str) -> str:
        return f"<tr><td>{label}</td><td class='num strong'>{sv}</td><td class='num'>{bv}</td></tr>"

    better = "pos" if s["total_return_pct"] >= b["total_return_pct"] else "neg"
    kpis = "".join(
        [
            _metric_card("Strategy total return", _fmt_pct(s["total_return_pct"]), f"Buy & hold: {_fmt_pct(b['total_return_pct'])}", "accent"),
            _metric_card("CAGR", _fmt_pct(s["cagr_pct"]), f"Over {s['days']} days"),
            _metric_card("Max drawdown", _fmt_pct(s["max_drawdown_pct"], signed=False), f"Buy & hold: {_fmt_pct(b['max_drawdown_pct'], signed=False)}"),
            _metric_card("Sharpe ratio", _fmt_num(s["sharpe"]), "Daily returns, 365d annualised"),
            _metric_card("Closed trades", str(s["trades"]), f"Win rate {_fmt_pct(s['win_rate_pct'], signed=False)}"),
        ]
    )
    compare_rows = "".join(
        [
            cmp_row("Total return", _fmt_pct(s["total_return_pct"]), _fmt_pct(b["total_return_pct"])),
            cmp_row("CAGR", _fmt_pct(s["cagr_pct"]), _fmt_pct(b["cagr_pct"])),
            cmp_row("Annualised volatility", _fmt_pct(s["annual_volatility_pct"], signed=False), _fmt_pct(b["annual_volatility_pct"], signed=False)),
            cmp_row("Sharpe ratio", _fmt_num(s["sharpe"]), _fmt_num(b["sharpe"])),
            cmp_row("Max drawdown", _fmt_pct(s["max_drawdown_pct"], signed=False), _fmt_pct(b["max_drawdown_pct"], signed=False)),
            cmp_row("Final equity ($10,000 start)", _fmt_money(s["final_equity"]), _fmt_money(b["final_equity"])),
        ]
    )
    trade_rows = _trade_rows_html(result.trades)
    if not trade_rows:
        trade_rows = "<tr><td colspan='8' style='text-align:center;color:#6B7C8C;padding:22px'>No closed trades in this test window.</td></tr>"
    note_trades = f"Showing the latest {min(len(result.trades), 40)} of {len(result.trades)} trades. Full trade log is in trades.csv." if result.trades else ""
    html_doc = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(pair_label)} — {html.escape(title)} Backtest | Chainlatch</title>
<style>
:root{{--ink:#07111c;--mint:#10b981;--muted:#6b7c8c;--line:#e4ecef;--bg:#f4f8f9;--red:#c24141}}
*{{box-sizing:border-box}} body{{margin:0;background:var(--bg);color:var(--ink);font:14px/1.5 -apple-system,'Segoe UI',Roboto,Arial,sans-serif}}
.hero{{background:radial-gradient(900px 340px at 12% -10%,#14384b 0%,transparent 60%),linear-gradient(135deg,#07111c,#0a1a28);color:#fff;padding:26px 0 30px}}
.wrap{{max-width:1120px;margin:0 auto;padding:0 22px}}
.brandrow{{display:flex;justify-content:space-between;align-items:center;gap:14px;margin-bottom:26px}}
.brand{{display:flex;align-items:center;gap:10px;font-weight:800;letter-spacing:-.02em;font-size:18px}}
.brand .mark{{width:32px;height:32px;border-radius:9px;background:linear-gradient(135deg,#9bffd9,#16b8d9);color:#06111b;display:grid;place-items:center;font-size:18px;font-weight:900}}
.hero .tag{{color:#9fb4c2;font-size:12px;letter-spacing:.12em;text-transform:uppercase;font-weight:700}}
h1{{margin:6px 0 8px;font-size:34px;letter-spacing:-.035em;line-height:1.08}} .hero p{{margin:0;color:#a9bcc9;max-width:760px}}
.badges{{display:flex;flex-wrap:wrap;gap:8px;margin-top:16px}} .badge{{border:1px solid rgba(255,255,255,.15);background:rgba(255,255,255,.05);padding:5px 10px;border-radius:99px;font-size:12px;color:#d5e4eb}}
.kpis{{display:grid;grid-template-columns:repeat(5,1fr);gap:10px;margin:-2px 0 14px}}
.kpi{{background:#fff;border:1px solid var(--line);border-radius:14px;padding:14px 15px 13px;min-height:104px}}
.kpi.accent{{border-color:#bfeadf;background:linear-gradient(180deg,#f5fffc,#fff)}}
.kpi-lab{{font-size:10.5px;font-weight:700;letter-spacing:.08em;text-transform:uppercase;color:var(--muted)}} .kpi-val{{font-size:25px;letter-spacing:-.03em;font-weight:800;margin-top:5px}} .kpi-sub{{font-size:11.5px;color:var(--muted);margin-top:2px}}
.grid{{display:grid;grid-template-columns:1.65fr 1fr;gap:14px;margin-bottom:14px}} .panel{{background:#fff;border:1px solid var(--line);border-radius:16px;padding:18px 18px 12px;min-width:0}}
.panel h2{{font-size:15px;margin:0 0 2px;letter-spacing:-.01em}} .panel .hint{{font-size:12px;color:var(--muted);margin-bottom:8px}}
.legend{{display:flex;gap:16px;flex-wrap:wrap;font-size:12px;color:#425466;margin:4px 0 4px}} .dot{{display:inline-block;width:18px;height:3px;border-radius:3px;vertical-align:middle;margin-right:6px}}
table{{width:100%;border-collapse:collapse}} th{{text-align:left;color:var(--muted);font-size:10.5px;letter-spacing:.07em;text-transform:uppercase;padding:0 8px 8px;border-bottom:1px solid var(--line)}} td{{padding:8px;border-bottom:1px solid #eef3f5;font-size:12.5px}} th.num,td.num{{text-align:right;font-variant-numeric:tabular-nums}} td.strong{{font-weight:800}} .pos{{color:#07835f;font-weight:700}} .neg{{color:var(--red);font-weight:700}}
.trade-wrap{{max-height:330px;overflow:auto}} .trade-wrap th{{position:sticky;top:0;background:#fff;padding-top:4px}}
.two{{display:grid;grid-template-columns:1fr 1fr;gap:14px;margin-bottom:14px}} .method p{{margin:9px 0;color:#425466;font-size:12.8px}} .method ul{{margin:8px 0 6px;padding-left:18px;color:#425466;font-size:12.8px}} .method li{{margin:4px 0}}
.foot{{display:flex;justify-content:space-between;gap:14px;flex-wrap:wrap;font-size:11.5px;color:var(--muted);padding:4px 2px 28px}}
@media(max-width:900px){{.kpis{{grid-template-columns:repeat(2,1fr)}} .grid,.two{{grid-template-columns:1fr}} h1{{font-size:27px}}}}
</style></head>
<body>
<header class="hero"><div class="wrap">
  <div class="brandrow"><div class="brand"><div class="mark">⚡</div>Chainlatch</div><div class="tag">Backtest report · sample</div></div>
  <h1>{html.escape(pair_label)} — {html.escape(title)}</h1>
  <p>Long-only breakout strategy tested on {s['days']} daily candles ({start} → {end}). Signals are confirmed at the close and executed at the next open. Costs of {p['cost_bps']:.0f} bps are charged on every entry and exit.</p>
  <div class="badges"><span class="badge">Entry: {p['entry_n']}-day high</span><span class="badge">Exit: {p['exit_n']}-day low</span><span class="badge">Next-open execution</span><span class="badge">Cost: {p['cost_bps']:.0f} bps / side</span><span class="badge">Start: {_fmt_money(p['initial_capital'])}</span></div>
</div></header>
<main class="wrap" style="padding-top:18px">
  <section class="kpis">{kpis}</section>
  <section class="panel" style="margin-bottom:14px">
    <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:12px;flex-wrap:wrap"><div><h2>Equity curve</h2><div class="hint">Growth of {_fmt_money(p['initial_capital'])} · net of costs</div></div>
    <div class="legend"><span><i class="dot" style="background:#10B981"></i>{html.escape(title)}</span><span><i class="dot" style="background:#7C8DA0"></i>Buy &amp; hold</span></div></div>
    {equity_svg}
  </section>
  <section class="panel" style="margin-bottom:14px">
    <h2>Drawdown</h2><div class="hint">Decline from the strategy's previous equity peak</div>
    {dd_svg}
  </section>
  <section class="grid">
    <div class="panel"><h2>Trade log</h2><div class="hint">{html.escape(note_trades)}</div>
      <div class="trade-wrap"><table><thead><tr><th>Entry</th><th>Exit</th><th class="num">Entry $</th><th class="num">Exit $</th><th class="num">Bars</th><th class="num">Gross</th><th class="num">Net</th><th class="num">P&amp;L</th></tr></thead><tbody>{trade_rows}</tbody></table></div>
    </div>
    <div class="panel"><h2>Strategy vs buy &amp; hold</h2><div class="hint">Same window, same starting capital</div>
      <table><thead><tr><th>Metric</th><th class="num">Strategy</th><th class="num">Buy &amp; hold</th></tr></thead><tbody>{compare_rows}</tbody></table>
      <div class="hint" style="margin-top:10px">Profit factor: <b>{_fmt_num(s['profit_factor'])}</b> · Avg trade: <b>{_fmt_pct(s['avg_trade_pct'])}</b> · Avg hold: <b>{_fmt_num(s['avg_bars_held'], 1)} days</b> · Time in market: <b>{_fmt_num(s['exposure_pct'], 1)}%</b></div>
    </div>
  </section>
  <section class="panel method" style="margin-bottom:14px">
    <h2>Methodology</h2>
    <div class="two">
      <div><ul>
        <li><b>Data:</b> Kraken public OHLC endpoint, daily candles, UTC timestamps. Duplicate or malformed candles are dropped.</li>
        <li><b>Entry:</b> close breaks above the highest high of the previous {p['entry_n']} candles → buy at the next candle's open.</li>
        <li><b>Exit:</b> close breaks below the lowest low of the previous {p['exit_n']} candles → sell at the next candle's open.</li>
      </ul></div>
      <div><ul>
        <li><b>Costs:</b> {p['cost_bps']:.0f} bps per side, deducted from equity on every fill. No leverage, no shorting, 100% allocation while in a trade.</li>
        <li><b>Metrics:</b> 365-day annualisation; Sharpe uses daily returns with a 0% risk-free rate; max drawdown uses daily closes.</li>
        <li><b>Open positions:</b> marked to the final close and closed for reporting.</li>
      </ul></div>
    </div>
    <p style="margin:8px 0 6px"><b>Important:</b> This is a historical simulation on a single asset and fixed parameters. It does not account for slippage beyond the fixed cost, liquidity, taxes, funding, or regime changes. Past performance does not predict future results — this report is not investment advice.</p>
  </section>
  <div class="foot"><span>Source: Kraken public API · Generated by Chainlatch Backtest Lab</span><span>Sample report — built in 48h · chainlatch</span></div>
</main></body></html>"""
    report_path = out_dir / "report.html"
    report_path.write_text(html_doc, encoding="utf-8")
    return report_path
