# Charts page

Charts any stored symbol with TradingView's open-source
[Lightweight Charts](https://github.com/tradingview/lightweight-charts) 5.2.

- **Page:** `chart_ops.py` holds the controls only.
- **Chart:** `operations/common/price_chart.py` describes panes and lines;
  `price_chart.html` draws them. Scanners and the symbol page use the same chart.
- **Data:** `services/market/price_history_service.py`, last 500 bars. Only the
  indicators being drawn are read.

Panes: price with optional EMA 3/5/7/9/10, SMA 20/50/100/200, Bollinger bands
and volume; RSI 9 with its EMA 3 and WMA 21; OBV with its SMA 13. Scanner charts
add relative strength.

The chart follows the light or dark theme. The library loads from jsDelivr with
an integrity hash, so charts need an internet connection. To upgrade it, change
`LIBRARY` and `INTEGRITY` together.
