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
        .st-key-chart_hero {
            position: relative;
            overflow: hidden;
            padding: 1.35rem 1.5rem;
            margin-bottom: 1.5rem;
            background:
                radial-gradient(circle at 88% 12%, color-mix(in srgb, ${teal_50} 17%, transparent) 0, transparent 32%),
                linear-gradient(120deg, color-mix(in srgb, ${blue_60} 8%, ${gray_0}) 0%, ${gray_0} 58%, color-mix(in srgb, ${teal_50} 8%, ${gray_0}) 100%);
            border: 1px solid ${gray_15};
            border-radius: 18px;
            box-shadow: ${shadow_large_card};
        }
        .st-key-chart_hero::before {
            content: "";
            position: absolute;
            inset: 0 auto 0 0;
            width: 5px;
            background: linear-gradient(180deg, ${blue_60}, ${teal_50}, ${violet_70});
        }
        .chart-eyebrow {
            margin-bottom: .35rem;
            color: ${blue_80};
            font-size: ${font_xsmall};
            font-weight: ${weight_bold};
            letter-spacing: .11em;
            text-transform: uppercase;
        }
        .chart-title {
            margin: 0;
            color: ${gray_90};
            font-size: ${font_display};
            font-weight: ${weight_extrabold};
            letter-spacing: -.025em;
            line-height: 1.15;
        }
        .chart-subtitle {
            max-width: 47rem;
            margin-top: .45rem;
            color: ${gray_70};
            font-size: ${font_body_small};
            line-height: 1.55;
        }
        .symbol-card {
            background: ${gray_0};
            border: 1px solid ${gray_20};
            border-left: 4px solid ${blue_60};
            border-radius: 12px;
            padding: 1rem 1.25rem;
            margin-bottom: 1rem;
            box-shadow: ${shadow_card};
        }
        .symbol-name {
            font-size: ${font_heading};
            font-weight: ${weight_bold};
            color: ${gray_90};
            margin: 0;
        }
        .symbol-meta {
            font-size: ${font_small};
            color: ${gray_70};
            margin-top: 0.25rem;
        }
        </style>
    """))

    # Hero section
    with st.container(key="chart_hero"):
        st.markdown("""
            <div class="chart-eyebrow">MARKET ANALYSIS</div>
            <h1 class="chart-title">Advanced Charting</h1>
            <p class="chart-subtitle">Interactive technical analysis with candlestick charts, moving averages, and volume indicators across multiple asset classes.</p>
        """, unsafe_allow_html=True)

    # Row 1: Asset Class and Symbol Selection
    col1, col2 = st.columns([1, 2])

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
            current_index = 0
            if st.session_state.chart_symbol_id:
                for i, opt in enumerate(symbol_options):
                    if opt["symbol_id"] == st.session_state.chart_symbol_id:
                        current_index = i
                        break

            selected_symbol = st.selectbox(
                "Select Symbol",
                options=symbol_options,
                index=current_index,
                format_func=lambda x: f"{x['symbol']} - {x['name']}",
                key="symbol_selector"
            )

            if selected_symbol:
                st.session_state.chart_symbol_id = selected_symbol["symbol_id"]
                st.session_state.chart_symbol_name = selected_symbol["symbol"]
        else:
            st.warning(f"No symbols found for {asset_display}")
            return

    # Row 2: Chart Controls
    col1, col2, col3 = st.columns([1, 1, 2])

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

    # Symbol Header Card
    st.markdown(f"""
        <div class="symbol-card">
            <h3 class="symbol-name">{selected_symbol['symbol']}</h3>
            <p class="symbol-meta">{selected_symbol['name']} • {selected_symbol['exchange']}</p>
        </div>
    """, unsafe_allow_html=True)

    # Prepare and render chart
    chart_data = prepare_chart_data(price_df, indicator_df, st.session_state.active_indicators)
    render_lightweight_chart(chart_data, st.session_state.chart_type, st.session_state.active_indicators)

    # Display metrics
    if not price_df.empty:
        latest = price_df.iloc[-1]
        col1, col2, col3, col4, col5, col6 = st.columns(6)

        with col1:
            st.metric("Open", f"₹{latest['open']:.2f}")
        with col2:
            st.metric("High", f"₹{latest['high']:.2f}")
        with col3:
            st.metric("Low", f"₹{latest['low']:.2f}")
        with col4:
            st.metric("Close", f"₹{latest['close']:.2f}")
        with col5:
            change_pct = latest.get('pct_price_change', 0)
            st.metric("Change", f"{change_pct:.2f}%", delta=f"{change_pct:.2f}%")
        with col6:
            volume = latest['volume']
            vol_display = f"{volume/1e6:.2f}M" if volume > 1e6 else f"{volume/1e3:.0f}K"
            st.metric("Volume", vol_display)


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
    padding:1rem;
}}
.chart-wrapper{{
    background:#FFFFFF;
    border-radius:16px;
    box-shadow:0 4px 14px rgba(15,23,42,.06);
    overflow:hidden;
    border:1px solid #E4E7EC;
}}
#chart-container{{width:100%;height:520px}}
#volume-container{{width:100%;height:140px;border-top:1px solid #E4E7EC}}
.chart-toolbar{{
    background:linear-gradient(135deg,#2563EB 0%,#0D9488 100%);
    padding:0.9rem 1.25rem;
    color:white;
    font-size:13px;
    font-weight:600;
    display:flex;
    align-items:center;
    gap:1rem;
}}
.chart-toolbar .label{{opacity:0.9;font-weight:500}}
.chart-toolbar .value{{font-weight:700}}
</style>
</head>
<body>
<div class="chart-wrapper">
    <div class="chart-toolbar">
        <span>📊</span>
        <span class="value">Interactive Chart</span>
        <span class="label">•</span>
        <span class="value">{len(chart_data['candlesticks'])} candles</span>
    </div>
    <div id="chart-container"></div>
    <div id="volume-container"></div>
</div>
<script>
try{{
const chartData={data_json};
if(!chartData.candlesticks||chartData.candlesticks.length===0)throw new Error('No data');

const chartEl=document.getElementById('chart-container');
const chart=LightweightCharts.createChart(chartEl,{{
width:chartEl.clientWidth,height:520,
layout:{{background:{{type:'solid',color:'#FFFFFF'}},textColor:'#111827',fontSize:12,fontFamily:'Inter,-apple-system,BlinkMacSystemFont,Segoe UI,Arial,sans-serif'}},
grid:{{vertLines:{{color:'#F1F5F9'}},horzLines:{{color:'#F1F5F9'}}}},
crosshair:{{mode:LightweightCharts.CrosshairMode.Normal,vertLine:{{color:'#2563EB',width:1,style:3}},horzLine:{{color:'#2563EB',width:1,style:3}}}},
rightPriceScale:{{borderColor:'#E4E7EC'}},
timeScale:{{borderColor:'#E4E7EC',timeVisible:true,secondsVisible:false}},
handleScroll:{{vertTouchDrag:true}},handleScale:{{axisPressedMouseMove:true}}
}});

const candleSeries=chart.addCandlestickSeries({{
upColor:'#16A34A',downColor:'#DC2626',borderVisible:false,
wickUpColor:'#16A34A',wickDownColor:'#DC2626',
priceFormat:{{type:'price',precision:2,minMove:0.01}}
}});
candleSeries.setData(chartData.candlesticks);

const indicators=chartData.indicators||{{}};
if(indicators.ema_9){{const s=chart.addLineSeries({{color:'#2563EB',lineWidth:2,title:'EMA 9',lastValueVisible:true,priceLineVisible:false}});s.setData(indicators.ema_9)}}
if(indicators.ema_21){{const s=chart.addLineSeries({{color:'#EA580C',lineWidth:2,title:'EMA 21',lastValueVisible:true,priceLineVisible:false}});s.setData(indicators.ema_21)}}
if(indicators.sma_20){{const s=chart.addLineSeries({{color:'#0D9488',lineWidth:2,title:'SMA 20',lastValueVisible:true,priceLineVisible:false}});s.setData(indicators.sma_20)}}
if(indicators.sma_50){{const s=chart.addLineSeries({{color:'#7C3AED',lineWidth:2,title:'SMA 50',lastValueVisible:true,priceLineVisible:false}});s.setData(indicators.sma_50)}}
if(indicators.sma_200){{const s=chart.addLineSeries({{color:'#DC2626',lineWidth:2,title:'SMA 200',lastValueVisible:true,priceLineVisible:false}});s.setData(indicators.sma_200)}}
if(indicators.bb_upper&&indicators.bb_middle&&indicators.bb_lower){{
const u=chart.addLineSeries({{color:'#94A3B8',lineWidth:1,lineStyle:2,title:'BB Upper',lastValueVisible:false,priceLineVisible:false}});u.setData(indicators.bb_upper);
const m=chart.addLineSeries({{color:'#94A3B8',lineWidth:1,title:'BB Middle',lastValueVisible:false,priceLineVisible:false}});m.setData(indicators.bb_middle);
const l=chart.addLineSeries({{color:'#94A3B8',lineWidth:1,lineStyle:2,title:'BB Lower',lastValueVisible:false,priceLineVisible:false}});l.setData(indicators.bb_lower)
}}

const volumeEl=document.getElementById('volume-container');
const volumeChart=LightweightCharts.createChart(volumeEl,{{
width:volumeEl.clientWidth,height:140,
layout:{{background:{{type:'solid',color:'#FFFFFF'}},textColor:'#111827',fontSize:11}},
grid:{{vertLines:{{visible:false}},horzLines:{{color:'#F1F5F9'}}}},
rightPriceScale:{{borderColor:'#E4E7EC',scaleMargins:{{top:0.1,bottom:0}}}},
timeScale:{{borderColor:'#E4E7EC',visible:false}}
}});

const volumeSeries=volumeChart.addHistogramSeries({{priceFormat:{{type:'volume'}},priceScaleId:''}});
volumeSeries.setData(chartData.volume);

chart.timeScale().subscribeVisibleLogicalRangeChange(r=>volumeChart.timeScale().setVisibleLogicalRange(r));
volumeChart.timeScale().subscribeVisibleLogicalRangeChange(r=>chart.timeScale().setVisibleLogicalRange(r));
window.addEventListener('resize',()=>{{chart.applyOptions({{width:chartEl.clientWidth}});volumeChart.applyOptions({{width:volumeEl.clientWidth}})}});
chart.timeScale().fitContent();
volumeChart.timeScale().fitContent();
}}catch(err){{document.body.innerHTML='<div style="padding:2rem;color:#DC2626;text-align:center">Error: '+err.message+'</div>'}}
</script>
</body>
</html>"""

    html_b64 = base64.b64encode(html_content.encode('utf-8')).decode('utf-8')
    data_uri = f"data:text/html;base64,{html_b64}"
    st.iframe(data_uri, height=720)
