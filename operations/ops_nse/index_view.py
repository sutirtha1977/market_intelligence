# operations/nse_dashboard/index_view.py

import streamlit as st
import pandas as pd
import urllib.parse

from services.index.nse_overview_service import get_index_overview
from core.styles import FONT_FAMILY
from core.widgets import style_radio

# --------------------------------------------------------------------------
TYPE_ORDER = [
    "Derivative Index",
    "Sectoral Index",
    "Broad Market Index"
]

# --------------------------------------------------------------------------
def display_index_overview():

    style_radio()

    df = get_index_overview()
    if df.empty:
        st.info("No data available")
        return

    df["Symbol"] = df["Symbol"].astype(str).str.upper()
    df["Type"] = df["Type"].astype(str)

    for col in ["SRT", "Min SRT", "Max SRT", "Close", "ATH", "52W High"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    df["%ATH"] = ((df["Close"] - df["ATH"]) / df["ATH"] * 100).round(1)
    df["%52W"] = ((df["Close"] - df["52W High"]) / df["52W High"] * 100).round(1)

    data_date = df["Date"].dropna().iloc[0] if "Date" in df.columns else "N/A"

    available_types = set(df["Type"].dropna().unique())
    types = [t for t in TYPE_ORDER if t in available_types]
    types += sorted(available_types - set(TYPE_ORDER))

    selected_type = st.radio(
        f"Data for {data_date}",
        options=types,
        index=0,
        horizontal=True
    )

    df = df[df["Type"] == selected_type]

    if df.empty:
        st.warning("No data for selected type")
        return

    # -----------------------------
    def pct_class(val):
        if pd.isna(val):
            return ""
        if val > -2:
            return "pct-strong"
        elif val > -8:
            return "pct-mid"
        else:
            return "pct-weak"

    def srt_class(val):
        if pd.isna(val):
            return ""
        if val < 0.9:
            return "low"
        elif val < 1.2:
            return "mid"
        else:
            return "high"

    # ================= HTML =================
    html = f"""
    <style>

        body {{
            background: #0f172a;
        }}

        .table-card {{
            background: rgba(255,255,255,0.05);
            backdrop-filter: blur(14px);
            border-radius: 16px;
            padding: 12px;
            box-shadow: 0 10px 30px rgba(0,0,0,0.6);
            border: 1px solid rgba(255,255,255,0.1);
        }}

        .srt-table {{
            width: 100%;
            border-collapse: separate;
            border-spacing: 0;
            font-family: {FONT_FAMILY};
            font-size: 13px;
            color: white;
        }}

        .srt-table th {{
            background: linear-gradient(180deg, #1e293b, #0f172a);
            color: #e2e8f0;
            text-align: center;
            font-weight: 700;
            padding: 12px;
            border-bottom: 1px solid rgba(255,255,255,0.1);
            position: sticky;
            top: 0;
        }}

        .srt-table td {{
            padding: 12px;
            text-align: center;
            border-bottom: 1px solid rgba(255,255,255,0.05);
        }}

        .srt-table tr {{
            transition: all 0.2s ease;
        }}

        .srt-table tr:hover {{
            transform: translateY(-3px) scale(1.01);
            background: rgba(255,255,255,0.05);
            box-shadow: 0 8px 20px rgba(0,0,0,0.6);
        }}

        .symbol {{
            text-align: left;
            font-weight: 700;
            color: #38bdf8;
        }}

        .close {{
            font-weight: 700;
            color: #facc15;
            font-size: 14px;
        }}

        .srt-pill {{
            padding: 6px 12px;
            border-radius: 10px;
            font-weight: 700;
            box-shadow: 0 0 10px rgba(255,255,255,0.2);
        }}

        .low {{
            background: #22c55e;
            color: black;
            box-shadow: 0 0 12px #22c55e;
        }}

        .mid {{
            background: #f59e0b;
            color: black;
            box-shadow: 0 0 12px #f59e0b;
        }}

        .high {{
            background: #ef4444;
            color: white;
            box-shadow: 0 0 14px #ef4444;
        }}

        .pct {{
            padding: 5px 10px;
            border-radius: 8px;
            font-weight: 700;
            display: inline-block;
        }}

        .pct-strong {{
            background: #16a34a;
            color: white;
            box-shadow: 0 0 10px #16a34a;
        }}

        .pct-mid {{
            background: #f59e0b;
            color: black;
            box-shadow: 0 0 10px #f59e0b;
        }}

        .pct-weak {{
            background: #dc2626;
            color: white;
            box-shadow: 0 0 10px #dc2626;
        }}

    </style>

    <div class="table-card">
    <table class="srt-table">
        <thead>
            <tr>
                <th>SYMBOL</th>
                <th>CLOSE</th>
                <th>SRT</th>
                <th>MIN</th>
                <th>MAX</th>
                <th>% ATH</th>
                <th>% 52W</th>
            </tr>
        </thead>
        <tbody>
    """

    for _, row in df.iterrows():
        html += f"""
        <tr>
            <td class="symbol">{row['Symbol']}</td>
            <td class="close">{int(row['Close']) if pd.notna(row['Close']) else '-'}</td>

            <td>
                <span class="srt-pill {srt_class(row['SRT'])}">
                    {round(row['SRT'],2) if pd.notna(row['SRT']) else '-'}
                </span>
            </td>

            <td>{round(row['Min SRT'],2) if pd.notna(row['Min SRT']) else '-'}</td>
            <td>{round(row['Max SRT'],2) if pd.notna(row['Max SRT']) else '-'}</td>

            <td>
                <span class="pct {pct_class(row['%ATH'])}">
                    {row['%ATH']}%
                </span>
            </td>

            <td>
                <span class="pct {pct_class(row['%52W'])}">
                    {row['%52W']}%
                </span>
            </td>
        </tr>
        """

    html += "</tbody></table></div>"

    html_data_url = "data:text/html;charset=utf-8," + urllib.parse.quote(html)

    st.iframe(html_data_url, height=520)