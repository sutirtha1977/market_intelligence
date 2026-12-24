# operations/ops_charts/chart_ops.py

"""
TradingView-style charting interface using Lightweight Charts.
Provides interactive candlestick charts with technical indicators.
"""

import streamlit as st
import pandas as pd
import json
import base64
from dataclasses import dataclass

from services.chart.chart_data_service import (
    get_price_data,
    get_indicator_data,
)
from services.chart.symbol_loader import get_symbols_for_asset_class
from config.db_config import ASSET_CHOICE_MAP
from core.styles import COLOR_MAP, DEFAULT_ACCENT, FONT_FAMILY, THEME


@dataclass(frozen=True)
class Tone:
    accent: str
    soft: str
    ink: str


TONE_CHART = Tone(DEFAULT_ACCENT.main, DEFAULT_ACCENT.soft, DEFAULT_ACCENT.dark)

CHART_STYLE = """
<style>
html, body, [class*="st-"], .stMarkdown, button, input { font-family: __FONT__; }
[data-testid="stIconMaterial"], span[class*="material-symbols"], span[class*="material-icons"],
[data-testid="stExpander"] summary span[class*="material"] {
  font-family: "Material Symbols Rounded", "Material Symbols Outlined", "Material Icons" !important; }
.block-container { max-width: 1600px; }

.chart-head { display: flex; align-items: center; flex-wrap: wrap; gap: .25rem .7rem; margin: .2rem 0 .8rem; }
.chart-title { font-size: 1.25rem; font-weight: 650; color: __TEXT__; }
.chart-chip { padding: .12rem .6rem; border-radius: 999px; font-size: .75rem; font-weight: 600;
  color: var(--chart-ink); background: var(--chart-soft); }
.chart-desc { flex-basis: 100%; max-width: 70ch; font-size: .88rem; color: __TEXT_2__; }

.st-key-chart_controls {
  background: __SURFACE__; border-color: __BORDER__; border-radius: 10px;
  box-shadow: __SHADOW__; border: 1px solid __BORDER__; padding: 1rem; margin-bottom: 1rem; }

.chart-strip { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 1px;
  margin: .5rem 0 .9rem; overflow: hidden; border: 1px solid __BORDER__; border-radius: 10px;
  background: __BORDER__; box-shadow: __SHADOW__; }
.chart-cell { padding: .7rem 1rem; background: __SURFACE__; }
.chart-label { font-size: .78rem; font-weight: 500; color: __TEXT_2__; }
.chart-val { font-size: 1.15rem; font-weight: 650; font-variant-numeric: tabular-nums; color: __TEXT__; }
.chart-cell:first-child .chart-val { font-size: 1.7rem; line-height: 1.25; color: var(--chart-ink); }

.chart-panel { background: __SURFACE__; border: 1px solid __BORDER__; border-radius: 10px;
  overflow: hidden; box-shadow: __SHADOW__; }
.chart-panel-title { padding: 0.75rem 1rem; background: __BORDER__; border-bottom: 1px solid __BORDER__;
  font-size: 0.9rem; font-weight: 600; color: __TEXT__; }

div[data-testid="stDataFrame"] { border: 1px solid __BORDER__; border-radius: 10px; overflow: hidden; }
</style>
"""


def inject_chart_css(tone: Tone) -> None:
    css = CHART_STYLE
    for token, value in {
        "__FONT__": FONT_FAMILY,
        "__TEXT__": THEME["text"],
        "__TEXT_2__": THEME["text_secondary"],
        "__BORDER__": THEME["border"],
        "__SURFACE__": THEME["surface"],
        "__SHADOW__": THEME["card_shadow"],
    }.items():
        css = css.replace(token, value)
    css += (
        f"<style>:root {{ --chart-accent: {tone.accent}; "
        f"--chart-soft: {tone.soft}; --chart-ink: {tone.ink}; }}</style>"
    )
    if hasattr(st, "html"):
        st.html(css)
    else:
        st.markdown(css, unsafe_allow_html=True)


def render_chart_operations():
    """Main entry point for TradingView-style charting."""

    # Inject scanner-style CSS
    inject_chart_css(TONE_CHART)

    # Initialize session state
    if "chart_asset_class_display" not in st.session_state:
        st.session_state.chart_asset_class_display = "INDIA Equity"
    if "chart_symbol_id" not in st.session_state:
        st.session_state.chart_symbol_id = None
    if "chart_symbol_name" not in st.session_state:
        st.session_state.chart_symbol_name = None
    if "chart_timeframe" not in st.session_state:
        st.session_state.chart_timeframe = "1d"
    if "chart_type" not in st.session_state:
        st.session_state.chart_type = "candlestick"
    if "active_indicators" not in st.session_state:
        st.session_state.active_indicators = []

    # Header
    st.markdown("""
        <div class="chart-head">
            <span class="chart-title">📊 Advanced Charting</span>
            <span class="chart-chip">Multi-Timeframe</span>
        </div>
    """, unsafe_allow_html=True)

    # Row 1: Asset Class and Symbol Selection
    col1, col2 = st.columns([1, 2], gap="medium")

    with col1:
        asset_display = st.selectbox(
            "Asset Class",
            options=list(ASSET_CHOICE_MAP.keys()),
            index=list(ASSET_CHOICE_MAP.keys()).index(st.session_state.chart_asset_class_display),
            key="asset_class_selector"
        )

        if asset_display != st.session_state.chart_asset_class_display:
            st.session_state.chart_asset_class_display = asset_display
            st.session_state.chart_symbol_id = None
            st.session_state.chart_symbol_name = None
            st.rerun()

        asset_class_key = ASSET_CHOICE_MAP[asset_display]

    with col2:
        symbol_options = get_symbols_for_asset_class(asset_class_key)

        if symbol_options:
            # Initialize search state
            if "symbol_search" not in st.session_state:
                st.session_state.symbol_search = ""

            # Search input
            search_query = st.text_input(
                "Search Symbol",
                value=st.session_state.symbol_search,
                placeholder="e.g., RELIANCE, AAPL, BTC",
                key="symbol_search_input",
                label_visibility="collapsed"
            )
            st.session_state.symbol_search = search_query

            # Filter symbols based on search
            filtered_symbols = []
            if search_query.strip():
                query_lower = search_query.lower()
                filtered_symbols = [
                    opt for opt in symbol_options
                    if query_lower in opt['symbol'].lower() or query_lower in opt['name'].lower()
                ]
            else:
                filtered_symbols = symbol_options[:100]  # Show only first 100 on load

            if not filtered_symbols:
                st.warning("No symbols match your search")
                return

            # Create compact labels for filtered symbols
            symbol_labels = [f"{opt['symbol']}" for opt in filtered_symbols]
            symbol_map = {f"{opt['symbol']}": opt for opt in filtered_symbols}

            current_index = 0
            if st.session_state.chart_symbol_id:
                for i, opt in enumerate(filtered_symbols):
                    if opt["symbol_id"] == st.session_state.chart_symbol_id:
                        current_index = i
                        break

            # Compact dropdown
            selected_symbol_ticker = st.selectbox(
                "Select Symbol",
                options=symbol_labels,
                index=min(current_index, len(symbol_labels) - 1) if symbol_labels else 0,
                key="symbol_selector",
                label_visibility="collapsed"
            )

            # Get the selected symbol object
            if selected_symbol_ticker in symbol_map:
                selected_symbol = symbol_map[selected_symbol_ticker]

                if selected_symbol:
                    st.session_state.chart_symbol_id = selected_symbol["symbol_id"]
                    st.session_state.chart_symbol_name = selected_symbol["symbol"]
        else:
            st.warning(f"No symbols found for {asset_display}")
            return

    # Row 2: Chart Controls
    col1, col2, col3 = st.columns([1, 1, 1.5], gap="medium")

    with col1:
        timeframe_map = {"Daily": "1d", "Weekly": "1wk", "Monthly": "1mo"}
        timeframe_display = {v: k for k, v in timeframe_map.items()}

        current_display = timeframe_display.get(st.session_state.chart_timeframe, "Daily")
        selected_display = st.selectbox(
            "Timeframe",
            options=["Daily", "Weekly", "Monthly"],
            index=["Daily", "Weekly", "Monthly"].index(current_display),
            key="timeframe_selector"
        )

        timeframe = timeframe_map[selected_display]
        if timeframe != st.session_state.chart_timeframe:
            st.session_state.chart_timeframe = timeframe
            st.rerun()

    with col2:
        chart_type_map = {"CANDLESTICK": "candlestick", "LINE": "line"}
        chart_type_display = {v: k for k, v in chart_type_map.items()}

        current_display = chart_type_display.get(st.session_state.chart_type, "CANDLESTICK")
        selected_display = st.selectbox(
            "Chart Style",
            options=["CANDLESTICK", "LINE"],
            index=["CANDLESTICK", "LINE"].index(current_display),
            key="chart_type_selector"
        )

        chart_type = chart_type_map[selected_display]
        if chart_type != st.session_state.chart_type:
            st.session_state.chart_type = chart_type
            st.rerun()

    with col3:
        # all_indicators = [
        #     "EMA 9", "EMA 21", "SMA 20", "SMA 50", "SMA 200",
        #     "Bollinger Bands", "Volume"
        # ]
        all_indicators = [
            "EMA 3", "EMA 5", "EMA 7", "EMA 9", "EMA 10",
            "SMA 20", "SMA 50", "SMA 100", "SMA 200",
            "Bollinger Bands", "Volume"
        ]
        indicators = st.multiselect(
            "Technical Indicators",
            options=all_indicators,
            default=st.session_state.active_indicators,
            key="indicator_selector"
        )
        if indicators != st.session_state.active_indicators:
            st.session_state.active_indicators = indicators
            st.rerun()

    # Fetch chart data
    if not st.session_state.chart_symbol_id:
        st.info("👆 Select an asset class and symbol to view charts")
        return

    price_df = get_price_data(
        st.session_state.chart_symbol_id,
        asset_class_key,
        st.session_state.chart_timeframe,
        limit=500
    )

    indicator_df = get_indicator_data(
        st.session_state.chart_symbol_id,
        asset_class_key,
        st.session_state.chart_timeframe,
        limit=500
    )

    if price_df.empty:
        st.warning(f"No price data found for {selected_symbol['symbol']}")
        return

    # Prepare and render chart
    chart_data = prepare_chart_data(price_df, indicator_df, st.session_state.active_indicators,
                                   selected_symbol["symbol"], st.session_state.chart_timeframe)

    if chart_data:
        st.markdown('<div class="chart-panel">', unsafe_allow_html=True)
        render_lightweight_chart(chart_data, st.session_state.chart_type, st.session_state.active_indicators)
        st.markdown('</div>', unsafe_allow_html=True)
    else:
        st.error("Could not prepare chart data")


def prepare_chart_data(price_df: pd.DataFrame, indicator_df: pd.DataFrame, active_indicators: list, symbol: str, timeframe: str) -> dict:
    """Prepare data in scanner's signal_chart format: rows array with all columns."""

    if price_df.empty or indicator_df.empty:
        return None

    # Merge price and indicators
    merged = pd.merge(price_df[["date", "open", "high", "low", "close", "volume"]],
                     indicator_df, on="date", how="left")

    # Ensure date column
    merged["date"] = pd.to_datetime(merged["date"], errors="coerce")
    merged = merged.dropna(subset=["date", "open", "high", "low", "close"])
    merged = merged.sort_values("date", kind="stable")

    # Convert date to time string format (YYYY-MM-DD)
    merged["time"] = merged["date"].dt.strftime("%Y-%m-%d")
    merged = merged.drop_duplicates("time", keep="last").reset_index(drop=True)
    merged = merged.drop("date", axis=1)

    # Calculate OBV SMA 13 if missing
    if "obv_sma_13" not in merged.columns and "obv" in merged.columns:
        merged["obv_sma_13"] = merged["obv"].rolling(13).mean()

    # Ensure numeric types
    numeric_cols = ["open", "high", "low", "close", "volume", "rsi_14", "obv"]
    for col in numeric_cols:
        if col in merged.columns:
            merged[col] = pd.to_numeric(merged[col], errors="coerce")

    # Convert to records format for scanner chart
    rows = json.loads(merged.to_json(orient="records"))

    return {
        "title": f"{symbol}, {timeframe.upper()}",
        "rows": rows,
        "short": False,
        "signal": None,
        "high": None,
        "low": None,
        "indicators": active_indicators
    }



def render_lightweight_chart(chart_data: dict, chart_type: str, active_indicators: list):
    """Render scanner-style multi-pane chart with rows data format."""

    data_json = json.dumps(chart_data)

    html_content = f"""
<style>
body{{margin:0;background:#fff;color:#131722;
  font:12px -apple-system,BlinkMacSystemFont,"Trebuchet MS",Roboto,Ubuntu,sans-serif}}
#box{{border:1px solid #e0e3eb;border-radius:6px;overflow:hidden}}
#bar{{display:flex;gap:2px;align-items:center;height:38px;padding:0 10px;border-bottom:1px solid #e0e3eb}}
#name{{font-weight:700;font-size:14px;margin-right:auto}}
button{{border:0;background:none;color:#131722;padding:4px 9px;border-radius:4px;cursor:pointer;font:inherit}}
button:hover{{background:#f0f3fa}}
button.on{{color:#2962ff;background:#e9efff}}
button:focus-visible{{outline:2px solid #2962ff}}
#wrap{{position:relative;height:780px}}
#chart{{position:absolute;inset:0}}
.legend{{position:absolute;left:10px;right:80px;z-index:3;pointer-events:none;line-height:18px}}
.legend span{{margin-right:10px;white-space:nowrap}}
</style>
<div id="box">
  <div id="bar"><span id="name"></span>
    <button data-n="13">3M</button><button data-n="26">6M</button>
    <button data-n="52" class="on">1Y</button><button data-n="0">All</button>
    <button id="log">Log</button></div>
  <div id="wrap"><div id="chart"></div></div>
</div>
<script src="https://cdn.jsdelivr.net/npm/lightweight-charts@5.2.0/dist/lightweight-charts.standalone.production.js"></script>
<script>
const D = {data_json};
const L = window.LightweightCharts;
const wrap = document.getElementById('wrap');
document.getElementById('name').textContent = D.title;

if (!L) wrap.textContent = 'Chart library could not load.';
else {{
const UP = '#26a69a', DOWN = '#ef5350', BLUE = '#2962ff', ORANGE = '#ff9800', INK = '#131722';
const chart = L.createChart(document.getElementById('chart'), {{
  autoSize: true,
  layout: {{background: {{color: '#fff'}}, textColor: INK, fontSize: 11,
           panes: {{separatorColor: '#e0e3eb'}}}},
  grid: {{vertLines: {{color: '#f0f3fa'}}, horzLines: {{color: '#f0f3fa'}}}},
  crosshair: {{mode: L.CrosshairMode.Normal}},
  rightPriceScale: {{borderColor: '#e0e3eb', minimumWidth: 70}},
  timeScale: {{borderColor: '#e0e3eb', rightOffset: 6}}
}});

const points = key => D.rows.map(r => r[key] == null ? {{time: r.time}} : {{time: r.time, value: r[key]}});
const groups = [[], [], [], []];
const line = (pane, key, label, color, width = 1, extra = {{}}) => {{
  const s = chart.addSeries(L.LineSeries, {{color, lineWidth: width, priceLineVisible: false,
    lastValueVisible: false, crosshairMarkerVisible: false, ...extra}}, pane);
  s.setData(points(key));
  groups[pane].push({{key, label, color}});
  return s;
}};

const candles = chart.addSeries(L.CandlestickSeries,
  {{upColor: UP, downColor: DOWN, borderVisible: false, wickUpColor: UP, wickDownColor: DOWN}});
candles.setData(D.rows);
['open', 'high', 'low', 'close'].forEach(k =>
  groups[0].push({{key: k, label: k[0].toUpperCase(), color: INK}}));

// Add indicators only if selected
const indicators = D.indicators || [];
const MA_COLORS = {{
  'EMA 3': '#00bcd4', 'EMA 5': '#8e24aa', 'EMA 7': '#6d4c41',
  'EMA 9': '#2962ff', 'EMA 10': '#ff9800',
  'SMA 20': '#e53935', 'SMA 50': '#2e7d32',
  'SMA 100': '#f9a825', 'SMA 200': '#880e4f'
}};
Object.entries(MA_COLORS).forEach(([label, color]) => {{
  if (indicators.includes(label))
    line(0, label.toLowerCase().replace(' ', '_'), label, color, 2);
}});
if (indicators.includes('Bollinger Bands')) {{
  line(0, 'bb_upper', 'BB upper', '#a8b8c8');
  line(0, 'bb_middle', 'BB middle', '#a8b8c8', 2);
  line(0, 'bb_lower', 'BB lower', '#a8b8c8');
}}

// Volume histogram
if (indicators.includes('Volume') && D.rows.some(r => r.volume != null)) {{
  const vol = chart.addSeries(L.HistogramSeries, {{priceScaleId: 'vol',
    priceFormat: {{type: 'volume'}}, lastValueVisible: false, priceLineVisible: false}});
  vol.setData(D.rows.map(r => ({{time: r.time, value: r.volume ?? 0,
    color: r.close >= r.open ? 'rgba(38,166,154,.35)' : 'rgba(239,83,80,.35)'}})));
  chart.priceScale('vol').applyOptions({{scaleMargins: {{top: .82, bottom: 0}}}});
}}

// RSI Pane (Pane 1) - always show RSI components
//const rsi = line(1, 'rsi_9', 'RSI 9', '#000000', 2, {{lastValueVisible: true}});
const rsi = line(1, 'rsi_9', 'RSI 9', '#000000', 2, {{lastValueVisible: true,
  autoscaleInfoProvider: () => ({{priceRange: {{minValue: 0, maxValue: 100}}}})}});
line(1, 'ema_rsi_9_3', 'EMA 3', '#26a69a', 1);
line(1, 'wma_rsi_9_21', 'WMA 21', '#ef5350', 1);
//groups[1].push({{key: 'rsi_9', label: 'RSI 9', color: '#000000'}});

// Add background areas to RSI pane
// const rsiAreaLow = chart.addSeries(L.AreaSeries, {{topColor: 'rgba(41, 98, 255, 0.1)', bottomColor: 'rgba(41, 98, 255, 0.0)', lineColor: 'transparent', lineWidth: 0}}, 1);
// const rsiAreaHigh = chart.addSeries(L.AreaSeries, {{topColor: 'rgba(38, 166, 154, 0.1)', bottomColor: 'rgba(38, 166, 154, 0.0)', lineColor: 'transparent', lineWidth: 0}}, 1);

// Set data for background areas
// rsiAreaLow.setData(D.rows.map(r => ({{time: r.time, value: 50}})));
// rsiAreaHigh.setData(D.rows.map(r => ({{time: r.time, value: 100}})));

// Add reference lines to RSI pane
const rsiLevel = (price, color, title) => {{
  rsi.createPriceLine({{price, color, title, lineWidth: 1, lineStyle: L.LineStyle.Dashed, axisLabelVisible: true}});
}};
rsiLevel(20, '#26a69a', '20');
rsiLevel(50, '#000000', '50');
rsiLevel(80, '#ef5350', '80');

line(2, 'placeholder', 'Reserved', BLUE, 2);
groups[2].push({{key: 'placeholder', label: 'Reserved', color: BLUE}});

// OBV Pane (Pane 3)
line(3, 'obv', 'OBV', '#00897b', 2, {{lastValueVisible: true, priceFormat: {{type: 'volume'}}}});
line(3, 'obv_sma_13', 'OBV SMA 13', ORANGE, 1, {{priceFormat: {{type: 'volume'}}}});

const level = (series, price, color, title, style = L.LineStyle.Dashed) => {{
  if (price != null) series.createPriceLine({{price, color, title, lineWidth: 1,
    lineStyle: style, axisLabelVisible: !!title}});
}};
level(rsi, 70, '#9598a1');
level(rsi, 30, '#9598a1');

chart.panes().forEach((p, i) => p.setStretchFactor([52, 18, 15, 15][i]));

const legends = groups.map(() => {{
  const el = wrap.appendChild(document.createElement('div'));
  el.className = 'legend';
  return el;
}});

const byTime = new Map(D.rows.map(r => [r.time, r]));
const format = new Intl.NumberFormat('en-IN', {{maximumFractionDigits: 2}});
const compact = new Intl.NumberFormat('en', {{notation: 'compact', maximumFractionDigits: 2}});

const show = time => {{
  const r = byTime.get(time) || D.rows[D.rows.length - 1];
  let top = 4;
  chart.panes().forEach((pane, i) => {{
    legends[i].style.top = top + 'px';
    top += pane.getHeight() + 1;
    legends[i].innerHTML = groups[i].map(g => {{
      const v = r[g.key];
      const color = 'ohlc'.includes(g.label.toLowerCase()) && g.label.length === 1
        ? (r.close >= r.open ? UP : DOWN) : g.color;
      const text = v == null ? 'n/a' : (g.key.startsWith('obv') ? compact : format).format(v);
      return `<span style="color:${{color}}">${{g.label}} ${{text}}</span>`;
    }}).join('');
  }});
}};

chart.subscribeCrosshairMove(p => show(p.time));
new ResizeObserver(() => requestAnimationFrame(() => show())).observe(wrap);

document.querySelectorAll('button[data-n]').forEach(b => b.onclick = () => {{
  document.querySelectorAll('button[data-n]').forEach(x => x.classList.toggle('on', x === b));
  const n = +b.dataset.n, last = D.rows.length - 1;
  if (!n) return chart.timeScale().fitContent();
  chart.timeScale().setVisibleLogicalRange(
    {{from: Math.max(0, last - n + 1), to: last + 6}});
}});
document.querySelector('button[data-n="52"]').click();
document.getElementById('log').onclick = e => {{
  const on = e.target.classList.toggle('on');
  candles.priceScale().applyOptions({{mode: on ? 1 : 0}});
}};
}}
</script>
"""

    html_b64 = base64.b64encode(html_content.encode('utf-8')).decode('utf-8')
    data_uri = f"data:text/html;base64,{html_b64}"
    st.iframe(data_uri, height=820)
