# operations/ops_charts/chart_ops.py

"""
TradingView-style charting interface using Lightweight Charts.
Provides interactive candlestick charts with technical indicators.
"""

import streamlit as st
import pandas as pd
import json
import base64
from services.chart.chart_data_service import (
    get_price_data,
    get_indicator_data,
)
from services.chart.symbol_loader import get_symbols_for_asset_class
from config.db_config import ASSET_CHOICE_MAP
from core.styles import resolve_css_style_tokens


def render_chart_operations():
    """Main entry point for TradingView-style charting."""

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

    # Custom CSS matching app design system
    st.html(resolve_css_style_tokens("""
        <style>
        .chart-header {
            margin-bottom: 1rem;
            padding-bottom: 0.75rem;
            border-bottom: 1px solid ${gray_15};
        }
        .chart-header h2 {
            margin: 0;
            color: ${gray_90};
            font-size: 1.125rem;
            font-weight: 600;
        }
        .chart-controls {
            background: ${gray_0};
            border: 1px solid ${gray_15};
            border-radius: 10px;
            padding: 1rem;
            margin-bottom: 1rem;
            box-shadow: ${shadow_card};
        }
        .control-row {
            display: grid;
            grid-template-columns: 1.5fr 2fr 2fr;
            gap: 1rem;
            margin-bottom: 0.75rem;
        }
        .control-row:last-child {
            margin-bottom: 0;
        }
        .summary-strip {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(140px, 1fr));
            gap: 1px;
            margin: 0.75rem 0 1rem;
            overflow: hidden;
            border: 1px solid ${gray_15};
            border-radius: 10px;
            background: ${gray_15};
            box-shadow: ${shadow_card};
        }
        .summary-cell {
            padding: 0.75rem 1rem;
            background: ${gray_0};
        }
        .summary-label {
            font-size: 0.75rem;
            font-weight: 500;
            color: ${gray_70};
            text-transform: uppercase;
            letter-spacing: 0.05em;
        }
        .summary-value {
            font-size: 1.1rem;
            font-weight: 650;
            color: ${gray_90};
            margin-top: 0.3rem;
        }
        .chart-panel {
            background: ${gray_0};
            border: 1px solid ${gray_15};
            border-radius: 10px;
            overflow: hidden;
            box-shadow: ${shadow_card};
        }
        .chart-panel-title {
            padding: 0.75rem 1rem;
            background: ${gray_5};
            border-bottom: 1px solid ${gray_15};
            font-size: 0.9rem;
            font-weight: 600;
            color: ${gray_80};
        }
        .multi-panel-container {
            display: grid;
            grid-template-columns: 1fr 280px;
            gap: 1rem;
        }
        .sidebar-panel {
            background: ${gray_0};
            border: 1px solid ${gray_15};
            border-radius: 10px;
            padding: 1rem;
            box-shadow: ${shadow_card};
        }
        .sidebar-metric {
            margin-bottom: 1rem;
            padding-bottom: 1rem;
            border-bottom: 1px solid ${gray_15};
        }
        .sidebar-metric:last-child {
            margin-bottom: 0;
            padding-bottom: 0;
            border-bottom: none;
        }
        .sidebar-label {
            font-size: 0.75rem;
            font-weight: 600;
            color: ${gray_70};
            text-transform: uppercase;
            letter-spacing: 0.05em;
        }
        .sidebar-value {
            font-size: 1.3rem;
            font-weight: 700;
            color: ${gray_90};
            margin-top: 0.4rem;
        }
        </style>
    """))

    # Compact header
    st.markdown("""
        <div class="chart-header">
            <h2>📊 Advanced Charting</h2>
        </div>
    """, unsafe_allow_html=True)

    # Controls Panel
    with st.container(key="chart_controls_container"):
        st.markdown('<div class="chart-controls">', unsafe_allow_html=True)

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
                    st.markdown('</div>', unsafe_allow_html=True)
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
                st.markdown('</div>', unsafe_allow_html=True)
                return

        # Row 2: Chart Controls
        col1, col2, col3 = st.columns([1, 1, 1.5], gap="medium")

        with col1:
            timeframe = st.selectbox(
                "Timeframe",
                options=["1d", "1wk", "1mo"],
                index=["1d", "1wk", "1mo"].index(st.session_state.chart_timeframe),
                key="timeframe_selector"
            )
            if timeframe != st.session_state.chart_timeframe:
                st.session_state.chart_timeframe = timeframe
                st.rerun()

        with col2:
            chart_type = st.selectbox(
                "Chart Style",
                options=["candlestick", "line", "area"],
                index=["candlestick", "line", "area"].index(st.session_state.chart_type),
                key="chart_type_selector"
            )
            if chart_type != st.session_state.chart_type:
                st.session_state.chart_type = chart_type
                st.rerun()

        with col3:
            all_indicators = [
                "EMA 9", "EMA 21", "SMA 20", "SMA 50", "SMA 200",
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

        st.markdown('</div>', unsafe_allow_html=True)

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

    # Summary Metrics Strip
    if not price_df.empty:
        latest = price_df.iloc[-1]
        summary_html = f"""
        <div class="summary-strip">
            <div class="summary-cell">
                <div class="summary-label">Open</div>
                <div class="summary-value">₹{latest['open']:.2f}</div>
            </div>
            <div class="summary-cell">
                <div class="summary-label">High</div>
                <div class="summary-value">₹{latest['high']:.2f}</div>
            </div>
            <div class="summary-cell">
                <div class="summary-label">Low</div>
                <div class="summary-value">₹{latest['low']:.2f}</div>
            </div>
            <div class="summary-cell">
                <div class="summary-label">Close</div>
                <div class="summary-value">₹{latest['close']:.2f}</div>
            </div>
            <div class="summary-cell">
                <div class="summary-label">Volume</div>
                <div class="summary-value">{latest['volume']/1e6:.1f}M</div>
            </div>
        </div>
        """
        st.markdown(summary_html, unsafe_allow_html=True)

    # Multi-panel layout: Chart (left) + Sidebar (right)
    chart_col, sidebar_col = st.columns([3.5, 1], gap="medium")

    with chart_col:
        # Prepare and render chart
        chart_data = prepare_chart_data(price_df, indicator_df, st.session_state.active_indicators)

        st.markdown('<div class="chart-panel">', unsafe_allow_html=True)
        st.markdown(f'<div class="chart-panel-title">📈 {selected_symbol["symbol"]} • {selected_symbol["name"][:30]} • {selected_symbol["exchange"]}</div>', unsafe_allow_html=True)
        render_lightweight_chart(chart_data, st.session_state.chart_type, st.session_state.active_indicators)
        st.markdown('</div>', unsafe_allow_html=True)

    with sidebar_col:
        st.markdown('<div class="sidebar-panel">', unsafe_allow_html=True)
        st.markdown('<div style="font-size:0.9rem;font-weight:600;color:#111827;margin-bottom:1rem;">Symbol Info</div>', unsafe_allow_html=True)

        # Symbol details
        st.markdown(f"""
            <div class="sidebar-metric">
                <div class="sidebar-label">Ticker</div>
                <div class="sidebar-value">{selected_symbol['symbol']}</div>
            </div>
            <div class="sidebar-metric">
                <div class="sidebar-label">Exchange</div>
                <div class="sidebar-value">{selected_symbol['exchange']}</div>
            </div>
            <div class="sidebar-metric">
                <div class="sidebar-label">Timeframe</div>
                <div class="sidebar-value">{st.session_state.chart_timeframe.upper()}</div>
            </div>
            <div class="sidebar-metric">
                <div class="sidebar-label">Chart Type</div>
                <div class="sidebar-value">{st.session_state.chart_type.capitalize()}</div>
            </div>
            <div class="sidebar-metric">
                <div class="sidebar-label">Data Points</div>
                <div class="sidebar-value">{len(price_df)}</div>
            </div>
        """, unsafe_allow_html=True)

        st.markdown('</div>', unsafe_allow_html=True)


def prepare_chart_data(price_df: pd.DataFrame, indicator_df: pd.DataFrame, active_indicators: list) -> dict:
    """Prepare data in format required by Lightweight Charts."""

    candlesticks = []
    for _, row in price_df.iterrows():
        candlesticks.append({
            "time": int(row["date"].timestamp()),
            "open": float(row["open"]) if pd.notna(row["open"]) else 0,
            "high": float(row["high"]) if pd.notna(row["high"]) else 0,
            "low": float(row["low"]) if pd.notna(row["low"]) else 0,
            "close": float(row["close"]) if pd.notna(row["close"]) else 0,
        })

    volume_data = []
    for _, row in price_df.iterrows():
        volume_data.append({
            "time": int(row["date"].timestamp()),
            "value": float(row["volume"]) if pd.notna(row["volume"]) else 0,
            "color": "#16A34A" if row["close"] >= row["open"] else "#DC2626"
        })

    indicators = {}

    if not indicator_df.empty:
        merged = pd.merge(price_df[["date"]], indicator_df, on="date", how="left")

        for indicator_name in active_indicators:
            if indicator_name == "EMA 9" and "ema_9" in merged.columns:
                indicators["ema_9"] = [
                    {"time": int(row["date"].timestamp()), "value": float(row["ema_9"])}
                    for _, row in merged.iterrows() if pd.notna(row["ema_9"])
                ]
            elif indicator_name == "EMA 21" and "ema_10" in merged.columns:
                indicators["ema_21"] = [
                    {"time": int(row["date"].timestamp()), "value": float(row["ema_10"])}
                    for _, row in merged.iterrows() if pd.notna(row["ema_10"])
                ]
            elif indicator_name == "SMA 20" and "sma_20" in merged.columns:
                indicators["sma_20"] = [
                    {"time": int(row["date"].timestamp()), "value": float(row["sma_20"])}
                    for _, row in merged.iterrows() if pd.notna(row["sma_20"])
                ]
            elif indicator_name == "SMA 50" and "sma_50" in merged.columns:
                indicators["sma_50"] = [
                    {"time": int(row["date"].timestamp()), "value": float(row["sma_50"])}
                    for _, row in merged.iterrows() if pd.notna(row["sma_50"])
                ]
            elif indicator_name == "SMA 200" and "sma_200" in merged.columns:
                indicators["sma_200"] = [
                    {"time": int(row["date"].timestamp()), "value": float(row["sma_200"])}
                    for _, row in merged.iterrows() if pd.notna(row["sma_200"])
                ]
            elif indicator_name == "Bollinger Bands":
                if all(col in merged.columns for col in ["bb_upper", "bb_middle", "bb_lower"]):
                    indicators["bb_upper"] = [
                        {"time": int(row["date"].timestamp()), "value": float(row["bb_upper"])}
                        for _, row in merged.iterrows() if pd.notna(row["bb_upper"])
                    ]
                    indicators["bb_middle"] = [
                        {"time": int(row["date"].timestamp()), "value": float(row["bb_middle"])}
                        for _, row in merged.iterrows() if pd.notna(row["bb_middle"])
                    ]
                    indicators["bb_lower"] = [
                        {"time": int(row["date"].timestamp()), "value": float(row["bb_lower"])}
                        for _, row in merged.iterrows() if pd.notna(row["bb_lower"])
                    ]

    return {
        "candlesticks": candlesticks,
        "volume": volume_data,
        "indicators": indicators
    }


def render_lightweight_chart(chart_data: dict, chart_type: str, active_indicators: list):
    """Render interactive chart using Lightweight Charts matching app design."""

    data_json = json.dumps(chart_data)

    # Convert candlestick data to line/area format
    line_data = []
    for candle in chart_data['candlesticks']:
        line_data.append({
            "time": candle["time"],
            "value": candle["close"]
        })

    html_content = f"""<!DOCTYPE html>
<html>
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1.0">
<script src="https://unpkg.com/lightweight-charts@4.1.3/dist/lightweight-charts.standalone.production.js"></script>
<style>
*{{margin:0;padding:0;box-sizing:border-box}}
body{{
    font-family:'Inter',-apple-system,BlinkMacSystemFont,'Segoe UI',Arial,sans-serif;
    background:#F6F7F9;
    padding:0.5rem;
}}
.chart-wrapper{{
    background:#FFFFFF;
    border-radius:12px;
    box-shadow:0 2px 8px rgba(15,23,42,.08);
    overflow:hidden;
    border:1px solid #E4E7EC;
}}
#chart-container{{width:100%;height:450px}}
#volume-container{{width:100%;height:120px;border-top:1px solid #E4E7EC}}
.chart-info{{
    padding:0.6rem 1rem;
    background:#F9FAFB;
    border-bottom:1px solid #E4E7EC;
    font-size:12px;
    color:#666;
    display:flex;
    gap:1.5rem;
}}
.chart-info span{{font-weight:500}}
</style>
</head>
<body>
<div class="chart-wrapper">
    <div class="chart-info">
        <span>📊 Chart Type: {chart_type.capitalize()}</span>
        <span>Candles: {len(chart_data['candlesticks'])}</span>
    </div>
    <div id="chart-container"></div>
    <div id="volume-container"></div>
</div>
<script>
try{{
const chartData={data_json};
const lineData={json.dumps(line_data)};
const chartType='{chart_type}';

if(!chartData.candlesticks||chartData.candlesticks.length===0)throw new Error('No data');

const chartEl=document.getElementById('chart-container');
const chart=LightweightCharts.createChart(chartEl,{{
width:chartEl.clientWidth,height:450,
layout:{{background:{{type:'solid',color:'#FFFFFF'}},textColor:'#111827',fontSize:12,fontFamily:'Inter,-apple-system,BlinkMacSystemFont,Segoe UI,Arial,sans-serif'}},
grid:{{vertLines:{{color:'#F1F5F9'}},horzLines:{{color:'#F1F5F9'}}}},
crosshair:{{mode:LightweightCharts.CrosshairMode.Normal,vertLine:{{color:'#2563EB',width:1,style:3}},horzLine:{{color:'#2563EB',width:1,style:3}}}},
rightPriceScale:{{borderColor:'#E4E7EC'}},
timeScale:{{borderColor:'#E4E7EC',timeVisible:true,secondsVisible:false}},
handleScroll:{{vertTouchDrag:true}},handleScale:{{axisPressedMouseMove:true}}
}});

// Add price series based on chart type
if(chartType==='candlestick'){{
    const candleSeries=chart.addCandlestickSeries({{
        upColor:'#16A34A',downColor:'#DC2626',borderVisible:false,
        wickUpColor:'#16A34A',wickDownColor:'#DC2626',
        priceFormat:{{type:'price',precision:2,minMove:0.01}}
    }});
    candleSeries.setData(chartData.candlesticks);
}}else if(chartType==='line'){{
    const lineSeries=chart.addLineSeries({{
        color:'#2563EB',lineWidth:2.5,
        priceFormat:{{type:'price',precision:2,minMove:0.01}},
        lastValueVisible:true
    }});
    lineSeries.setData(lineData);
}}else if(chartType==='area'){{
    const areaSeries=chart.addAreaSeries({{
        topColor:'rgba(37, 99, 235, 0.3)',
        bottomColor:'rgba(37, 99, 235, 0.0)',
        lineColor:'#2563EB',
        lineWidth:2.5,
        priceFormat:{{type:'price',precision:2,minMove:0.01}},
        lastValueVisible:true
    }});
    areaSeries.setData(lineData);
}}

// Add indicators
const indicators=chartData.indicators||{{}};
if(indicators.ema_9){{const s=chart.addLineSeries({{color:'#EA580C',lineWidth:1.5,title:'EMA 9',lastValueVisible:false,priceLineVisible:false}});s.setData(indicators.ema_9)}}
if(indicators.ema_21){{const s=chart.addLineSeries({{color:'#F59E0B',lineWidth:1.5,title:'EMA 21',lastValueVisible:false,priceLineVisible:false}});s.setData(indicators.ema_21)}}
if(indicators.sma_20){{const s=chart.addLineSeries({{color:'#0D9488',lineWidth:1.5,title:'SMA 20',lastValueVisible:false,priceLineVisible:false}});s.setData(indicators.sma_20)}}
if(indicators.sma_50){{const s=chart.addLineSeries({{color:'#7C3AED',lineWidth:1.5,title:'SMA 50',lastValueVisible:false,priceLineVisible:false}});s.setData(indicators.sma_50)}}
if(indicators.sma_200){{const s=chart.addLineSeries({{color:'#DC2626',lineWidth:1.5,title:'SMA 200',lastValueVisible:false,priceLineVisible:false}});s.setData(indicators.sma_200)}}
if(indicators.bb_upper&&indicators.bb_middle&&indicators.bb_lower){{
    const u=chart.addLineSeries({{color:'#94A3B8',lineWidth:0.8,lineStyle:2,title:'BB Upper',lastValueVisible:false,priceLineVisible:false}});u.setData(indicators.bb_upper);
    const m=chart.addLineSeries({{color:'#94A3B8',lineWidth:1,title:'BB Middle',lastValueVisible:false,priceLineVisible:false}});m.setData(indicators.bb_middle);
    const l=chart.addLineSeries({{color:'#94A3B8',lineWidth:0.8,lineStyle:2,title:'BB Lower',lastValueVisible:false,priceLineVisible:false}});l.setData(indicators.bb_lower)
}}

// Volume chart
const volumeEl=document.getElementById('volume-container');
const volumeChart=LightweightCharts.createChart(volumeEl,{{
width:volumeEl.clientWidth,height:120,
layout:{{background:{{type:'solid',color:'#FFFFFF'}},textColor:'#111827',fontSize:10}},
grid:{{vertLines:{{visible:false}},horzLines:{{color:'#F1F5F9'}}}},
rightPriceScale:{{borderColor:'#E4E7EC',scaleMargins:{{top:0.2,bottom:0}}}},
timeScale:{{borderColor:'#E4E7EC',visible:false}}
}});

const volumeSeries=volumeChart.addHistogramSeries({{priceFormat:{{type:'volume'}},priceScaleId:''}});
volumeSeries.setData(chartData.volume);

// Sync charts
chart.timeScale().subscribeVisibleLogicalRangeChange(r=>volumeChart.timeScale().setVisibleLogicalRange(r));
volumeChart.timeScale().subscribeVisibleLogicalRangeChange(r=>chart.timeScale().setVisibleLogicalRange(r));

// Handle resize
window.addEventListener('resize',()=>{{
    chart.applyOptions({{width:chartEl.clientWidth}});
    volumeChart.applyOptions({{width:volumeEl.clientWidth}});
}});

chart.timeScale().fitContent();
volumeChart.timeScale().fitContent();
}}catch(err){{document.body.innerHTML='<div style="padding:2rem;color:#DC2626;text-align:center;font-family:system-ui">Error: '+err.message+'</div>'}}
</script>
</body>
</html>"""

    html_b64 = base64.b64encode(html_content.encode('utf-8')).decode('utf-8')
    data_uri = f"data:text/html;base64,{html_b64}"
    st.iframe(data_uri, height=620)
