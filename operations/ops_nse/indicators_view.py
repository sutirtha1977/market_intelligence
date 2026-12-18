# operations/nse_dashboard/indicators_view.py

import streamlit as st
from streamlit_option_menu import option_menu
import base64
from core.widgets import get_horizontal_internal_tab_styles
from core.tokens import DARK, LIGHT

# --------------------------------------------------------------------------
def html_to_data_uri(html: str) -> str:
    """Safe UTF-8 encoding for iframe rendering"""
    return "data:text/html;base64," + base64.b64encode(
        html.encode("utf-8")
    ).decode("utf-8")

# --------------------------------------------------------------------------
def render_rsi_view(timeframe):

    from services.nse.nse_overview_service import fetch_index_rsi_crossovers

    palette = DARK if getattr(st.context.theme, "type", "light") == "dark" else LIGHT
    df_30_50 = fetch_index_rsi_crossovers(30, 50, timeframe=timeframe)
    df_50_80 = fetch_index_rsi_crossovers(50, 80, timeframe=timeframe)

    # ================= TABLE BUILDER =================
    def build_table(df, title, title_class):

        if df is None or df.empty:
            return f"""
            <div class="card">
                <div class="card-title {title_class}">{title}</div>
                <div class="empty">No Data</div>
            </div>
            """

        rows_html = ""

        for _, row in df.iterrows():

            rsi = row["RSI_9"]

            if rsi >= 70:
                cls = "rsi-high"
            elif rsi >= 50:
                cls = "rsi-mid"
            else:
                cls = "rsi-low"

            rows_html += f"""
            <tr>
                <td class="symbol">{row['Symbol']}</td>
                <td><span class="rsi-pill {cls}">{round(rsi,2)}</span></td>
                <td>{round(row['WMA_RSI_9_21'],2)}</td>
            </tr>
            """

        return f"""
        <div class="card">
            <div class="card-title {title_class}">{title}</div>
            <table>
                <thead>
                    <tr>
                        <th>Symbol</th>
                        <th>RSI(9)</th>
                        <th>WMA</th>
                    </tr>
                </thead>
                <tbody>
                    {rows_html}
                </tbody>
            </table>
        </div>
        """

    # ================= HTML =================
    html = f"""
    <style>

    body {{
        font-family: -apple-system, BlinkMacSystemFont, sans-serif;
        background: {palette["bg"]};
        color: {palette["text"]};
    }}

    .container {{
        display: grid;
        grid-template-columns: 1fr 1fr;
        gap: 18px;
        padding: 6px;
    }}

    .card {{
        background: linear-gradient(145deg, {palette["surface"]}, {palette["surface_alt"]});
        border-radius: 16px;
        padding: 16px;
        box-shadow: 0 10px 25px rgba(0,0,0,0.08),
                    inset 0 1px 0 rgba(255,255,255,0.6);
        border: 1px solid {palette["border"]};
        transition: all 0.25s ease;
    }}

    .card:hover {{
        transform: translateY(-4px);
        box-shadow: 0 18px 40px rgba(0,0,0,0.12);
    }}

    .card-title {{
        font-size: 15px;
        font-weight: 700;
        margin-bottom: 12px;
        text-align: center;
        padding: 8px;
        border-radius: 10px;
        color: white;
    }}

    .title-green {{
        background: linear-gradient(90deg, #22c55e, #16a34a);
    }}

    .title-orange {{
        background: linear-gradient(90deg, #f59e0b, #d97706);
    }}

    table {{
        width: 100%;
        border-collapse: collapse;
        font-size: 13px;
    }}

    th {{
        text-align: center;
        padding: 10px;
        background: {palette["surface_alt"]};
        color: {palette["text_2"]};
        border-bottom: 1px solid {palette["border"]};
        font-weight: 600;
    }}

    td {{
        padding: 10px;
        text-align: center;
        border-bottom: 1px solid {palette["border"]};
        color: {palette["text_2"]};
        font-size: 11px;
    }}

    .symbol {{
        text-align: left;
        font-weight: 600;
        color: {palette["text"]};
    }}

    tr:hover {{
        background: {palette["surface_alt"]};
    }}

    .rsi-pill {{
        padding: 5px 10px;
        border-radius: 10px;
        font-weight: 700;
        display: inline-block;
        min-width: 55px;
    }}

    .rsi-low {{
        background: {palette["up_bg"]};
        color: {palette["up"]};
    }}

    .rsi-mid {{
        background: color-mix(in srgb, #f59e0b 16%, {palette["surface"]});
        color: {"#F4B860" if palette is DARK else "#92400e"};
    }}

    .rsi-high {{
        background: {palette["down_bg"]};
        color: {palette["down"]};
    }}

    .empty {{
        padding: 30px;
        text-align: center;
        color: {palette["muted"]};
        border: 1px dashed {palette["border"]};
        border-radius: 12px;
        background: {palette["surface"]};
    }}

    </style>

    <div class="container">
        {build_table(df_30_50, "RSI 30-50 Breakout", "title-green")}
        {build_table(df_50_80, "RSI 50-80 Momentum", "title-orange")}
    </div>
    """

    st.iframe(
        html_to_data_uri(html),
        height=600,
        alt=f"NSE index RSI crossover tables for the {timeframe} timeframe",
    )

# --------------------------------------------------------------------------
def index_daily_tab():
    render_rsi_view("1d")

def index_weekly_tab():
    render_rsi_view("1wk")

def index_monthly_tab():
    render_rsi_view("1mo")

# --------------------------------------------------------------------------
def display_index_indicators():
    tab_choice = option_menu(
        menu_title=None,
        options=["DAILY", "WEEKLY", "MONTHLY"],
        icons=["sun-fill", "clock-history", "calendar-check"],
        menu_icon="bar-chart-line-fill",
        default_index=0,
        orientation="horizontal",
        styles=get_horizontal_internal_tab_styles()
    )

    if tab_choice == "DAILY":
        index_daily_tab()
    elif tab_choice == "WEEKLY":
        index_weekly_tab()
    elif tab_choice == "MONTHLY":
        index_monthly_tab()
