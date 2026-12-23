# operations/ops_scanners/signal_chart.py
import html
import json
from typing import Any

import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

from services.equity.yahoo.yahoo_data_service import fetch_asset_data_around_date

LIBRARY = ("https://cdn.jsdelivr.net/npm/lightweight-charts@5.2.0/"
           "dist/lightweight-charts.standalone.production.js")
HEIGHT = 780
VALUES = ["open", "high", "low", "close", "bb_upper", "bb_middle", "bb_lower",
          "sma_50", "rsi_9", "ema_rsi_9_3", "wma_rsi_9_21", "rs", "rs_ma", "obv"]

PAGE = """
<style>
body{margin:0;background:#fff;color:#131722;
  font:12px -apple-system,BlinkMacSystemFont,"Trebuchet MS",Roboto,Ubuntu,sans-serif}
#box{border:1px solid #e0e3eb;border-radius:6px;overflow:hidden}
#bar{display:flex;gap:2px;align-items:center;height:38px;padding:0 10px;border-bottom:1px solid #e0e3eb}
#name{font-weight:700;font-size:14px;margin-right:auto}
button{border:0;background:none;color:#131722;padding:4px 9px;border-radius:4px;cursor:pointer;font:inherit}
button:hover{background:#f0f3fa}
button.on{color:#2962ff;background:#e9efff}
button:focus-visible{outline:2px solid #2962ff}
#wrap{position:relative;height:__H__px}
#chart{position:absolute;inset:0}
.legend{position:absolute;left:10px;right:80px;z-index:3;pointer-events:none;line-height:18px}
.legend span{margin-right:10px;white-space:nowrap}
</style>
<div id="box">
  <div id="bar"><span id="name"></span>
    <button data-n="13">3M</button><button data-n="26">6M</button>
    <button data-n="52" class="on">1Y</button><button data-n="0">All</button>
    <button id="log">Log</button></div>
  <div id="wrap"><div id="chart"></div></div>
</div>
<script src="__LIB__"></script>
<script>
const D = __DATA__, L = window.LightweightCharts;
const wrap = document.getElementById('wrap');
document.getElementById('name').textContent = D.title;
if (!L) wrap.textContent = 'The chart library could not load. Check your internet connection.';
else {
const UP = '#26a69a', DOWN = '#ef5350', BLUE = '#2962ff', ORANGE = '#ff9800', INK = '#131722';
const chart = L.createChart(document.getElementById('chart'), {
  autoSize: true,
  layout: {background: {color: '#fff'}, textColor: INK, fontSize: 11,
           panes: {separatorColor: '#e0e3eb'}},
  grid: {vertLines: {color: '#f0f3fa'}, horzLines: {color: '#f0f3fa'}},
  crosshair: {mode: L.CrosshairMode.Normal},
  rightPriceScale: {borderColor: '#e0e3eb', minimumWidth: 70},
  timeScale: {borderColor: '#e0e3eb', rightOffset: 6}
});
const points = key => D.rows.map(r => r[key] == null ? {time: r.time} : {time: r.time, value: r[key]});
const groups = [[], [], [], []];
const line = (pane, key, label, color, width = 1, extra = {}) => {
  const s = chart.addSeries(L.LineSeries, {color, lineWidth: width, priceLineVisible: false,
    lastValueVisible: false, crosshairMarkerVisible: false, ...extra}, pane);
  s.setData(points(key));
  groups[pane].push({key, label, color});
  return s;
};

const candles = chart.addSeries(L.CandlestickSeries,
  {upColor: UP, downColor: DOWN, borderVisible: false, wickUpColor: UP, wickDownColor: DOWN});
candles.setData(D.rows);
['open', 'high', 'low', 'close'].forEach(k =>
  groups[0].push({key: k, label: k[0].toUpperCase(), color: INK}));
line(0, 'sma_20', 'SMA 20', '#e53935', 2);
line(0, 'sma_50', 'SMA 50', '#2e7d32', 2);
line(0, 'bb_upper', 'BB upper', '#5b8def');
line(0, 'bb_lower', 'BB lower', '#5b8def');

if (D.rows.some(r => r.volume != null)) {
  const vol = chart.addSeries(L.HistogramSeries, {priceScaleId: 'vol',
    priceFormat: {type: 'volume'}, lastValueVisible: false, priceLineVisible: false});
  vol.setData(D.rows.map(r => ({time: r.time, value: r.volume ?? 0,
    color: r.close >= r.open ? 'rgba(38,166,154,.35)' : 'rgba(239,83,80,.35)'})));
  chart.priceScale('vol').applyOptions({scaleMargins: {top: .82, bottom: 0}});
}

const rsi = line(1, 'rsi_9', 'RSI 9', '#000000', 2, {lastValueVisible: true});
line(1, 'ema_rsi_9_3', 'EMA 3', UP);
line(1, 'wma_rsi_9_21', 'WMA 21', DOWN);
const rs = line(2, 'rs', 'RS', BLUE, 2, {lastValueVisible: true,
  priceFormat: {type: 'price', precision: 2, minMove: 0.01}});
line(2, 'rs_ma', 'RS average', ORANGE);
line(3, 'obv', 'OBV', '#00897b', 2, {lastValueVisible: true, priceFormat: {type: 'volume'}});
line(3, 'obv_sma_13', 'OBV SMA 13', ORANGE, 1, {priceFormat: {type: 'volume'}});

const level = (series, price, color, title, style = L.LineStyle.Dashed) => {
  if (price != null) series.createPriceLine({price, color, title, lineWidth: 1,
    lineStyle: style, axisLabelVisible: !!title});
};
level(candles, D.high, UP, 'Signal high', L.LineStyle.Solid);
level(candles, D.low, DOWN, 'Signal low', L.LineStyle.Solid);
level(rsi, 70, '#9598a1'); level(rsi, 30, '#9598a1');
level(rs, 0, '#9598a1', '', L.LineStyle.Solid);
L.createSeriesMarkers(candles, [{time: D.signal, text: 'Signal',
  position: D.short ? 'aboveBar' : 'belowBar',
  shape: D.short ? 'arrowDown' : 'arrowUp', color: D.short ? DOWN : BLUE}]);

chart.panes().forEach((p, i) => p.setStretchFactor([52, 18, 15, 15][i]));

const legends = groups.map(() => {
  const el = wrap.appendChild(document.createElement('div'));
  el.className = 'legend';
  return el;
});
const byTime = new Map(D.rows.map(r => [r.time, r]));
const format = new Intl.NumberFormat('en-IN', {maximumFractionDigits: 2});
const compact = new Intl.NumberFormat('en', {notation: 'compact', maximumFractionDigits: 2});
const show = time => {
  const r = byTime.get(time) || D.rows[D.rows.length - 1];
  let top = 4;
  chart.panes().forEach((pane, i) => {
    legends[i].style.top = top + 'px';
    top += pane.getHeight() + 1;
    legends[i].innerHTML = groups[i].map(g => {
      const v = r[g.key];
      const color = 'ohlc'.includes(g.label.toLowerCase()) && g.label.length === 1
        ? (r.close >= r.open ? UP : DOWN) : g.color;
      const text = v == null ? 'n/a' : (g.key.startsWith('obv') ? compact : format).format(v);
      return `<span style="color:${color}">${g.label} ${text}</span>`;
    }).join('');
  });
};
chart.subscribeCrosshairMove(p => show(p.time));
new ResizeObserver(() => requestAnimationFrame(() => show())).observe(wrap);

const at = D.rows.findIndex(r => r.time === D.signal);
document.querySelectorAll('button[data-n]').forEach(b => b.onclick = () => {
  document.querySelectorAll('button[data-n]').forEach(x => x.classList.toggle('on', x === b));
  const n = +b.dataset.n, last = D.rows.length - 1;
  if (!n) return chart.timeScale().fitContent();
  chart.timeScale().setVisibleLogicalRange(
    {from: Math.max(0, Math.min(last - n + 1, at - 6)), to: last + 6});
});
document.querySelector('button[data-n="52"]').click();
document.getElementById('log').onclick = e => {
  const on = e.target.classList.toggle('on');
  candles.priceScale().applyOptions({mode: on ? 1 : 0});
};
}
</script>
"""


@st.cache_data(ttl="15m", show_spinner=False)
def _load_signal_chart_data(
    symbol_id: int,
    asset_key: str,
    signal_date: str,
    timeframe: str,
) -> pd.DataFrame:
    return fetch_asset_data_around_date(
        symbol_id=symbol_id, asset_key=asset_key, date=signal_date,
        timeframe=timeframe, daysahead=300, daysback=300,
    )


def summary_strip(cells: list[tuple[str, str]]) -> str:
    body = "".join(
        f'<div class="sc-cell"><div class="sc-label">{html.escape(label)}</div>'
        f'<div class="sc-val">{html.escape(value)}</div></div>'
        for label, value in cells
    )
    return f'<div class="sc-strip">{body}</div>'


def _number(value: Any) -> float | None:
    number = pd.to_numeric(value, errors="coerce")
    return float(number) if pd.notna(number) else None


def _clean(data: pd.DataFrame) -> pd.DataFrame:
    """Valid, sorted, one row per date."""
    missing = {"date", *VALUES}.difference(data.columns)
    if missing:
        raise ValueError(f"Missing chart data columns: {sorted(missing)}")
    columns = VALUES + [c for c in ("obv_sma_13", "sma_20", "volume") if c in data.columns]
    frame = data[["date", *columns]].copy()
    frame["date"] = pd.to_datetime(frame["date"], errors="coerce")
    frame[columns] = frame[columns].apply(pd.to_numeric, errors="coerce")
    frame = (
        frame.dropna(subset=["date", "open", "high", "low", "close"])
        .sort_values("date", kind="stable")
    )
    frame["time"] = frame.pop("date").dt.strftime("%Y-%m-%d")
    frame = frame.drop_duplicates("time", keep="last").reset_index(drop=True)
    if "obv_sma_13" not in frame.columns:  # first 12 bars stay blank
        frame["obv_sma_13"] = frame["obv"].rolling(13).mean()
    if "sma_20" not in frame.columns:  # Bollinger middle band is the 20 SMA
        frame["sma_20"] = frame["bb_middle"]
    if frame.empty:
        raise ValueError("No valid price rows to chart")
    return frame


def render_chart_pane(
    signal: pd.Series | None,
    symbol: str | None,
    symbol_id: Any,
    signal_date: Any,
    asset_key: str | None,
    side: str,
    key_prefix: str,
) -> None:
    """Load one signal's price history and draw it."""
    st.markdown("#### Price chart")
    if signal is None:
        st.caption("Select a signal row to see its chart.")
        return
    symbol_id = _number(symbol_id)
    if symbol_id is None or signal_date is None or pd.isna(signal_date):
        st.error("The selected signal needs a valid symbol ID and signal date.")
        return
    if not asset_key:
        st.error("The asset type is unavailable. Run the scan again.")
        return
    signal_date = pd.Timestamp(signal_date)
    timeframe = str(signal.get("Signal Timeframe", "1wk"))

    try:
        with st.spinner("Loading price history..."):
            data = _load_signal_chart_data(
                int(symbol_id),
                asset_key,
                signal_date.date().isoformat(),
                timeframe,
            )
        timeframe_data = data.loc[data["timeframe"] == timeframe]
        if timeframe_data.empty:
            st.info(f"No {timeframe} price history found for this signal.")
            return
        frame = _clean(timeframe_data)

        # Last bar on or before the signal date
        at = max(int((frame["time"] <= f"{signal_date:%Y-%m-%d}").sum()) - 1, 0)
        entry, latest = frame["close"].iloc[at], frame["close"].iloc[-1]
        move = (latest / entry - 1) * 100 if entry else 0.0
        if side == "Short":
            move = -move
        st.markdown(summary_strip([
            (f"Move in {side.lower()} direction", f"{move:+.2f}%"),
            ("Signal bar close", f"{entry:,.2f}"),
            ("Last close shown", f"{latest:,.2f}"),
            ("Signal date", f"{signal_date:%d-%b-%Y}"),
        ]), unsafe_allow_html=True)

        payload = json.dumps({
            "title": f"{symbol or int(symbol_id)}, {timeframe}",
            "rows": json.loads(frame.to_json(orient="records")),
            "signal": frame["time"].iloc[at],
            "high": _number(signal.get("signal_high")),
            "low": _number(signal.get("signal_low")),
            "short": side == "Short",
        }).replace("<", "\\u003c")
        page = (PAGE.replace("__H__", str(HEIGHT - 42))
                .replace("__LIB__", LIBRARY).replace("__DATA__", payload))

        if hasattr(st, "iframe"):
            st.iframe(page, height=HEIGHT)
        else:  # older Streamlit
            components.html(page, height=HEIGHT)
    except Exception as e:
        st.error(f"Could not load the chart: {e}")