# app.py
import streamlit as st
from html import escape
from datetime import datetime, time
from zoneinfo import ZoneInfo

from core.styles import (
    FONT_FAMILY,
    THEME,
)
from core.widgets import apply_widget_styles
from core.navigation import run_navigation
from core.tokens import css_variables
# ============================================================================
# MARKET STATUS (NSE cash session, IST, Mon-Fri 09:15-15:30)
# Exchange holidays are not considered here.
# ============================================================================
IST = ZoneInfo("Asia/Kolkata")

def get_market_status():
    now = datetime.now(IST)
    is_open = now.weekday() < 5 and time(9, 15) <= now.time() <= time(15, 30)
    return is_open, now


# ============================================================================
# GLOBAL CSS
# ============================================================================

def get_app_css():

    return f"""
    <style>
    @import url("https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap");
    @import url("https://cdnjs.cloudflare.com/ajax/libs/bootstrap-icons/1.11.3/font/bootstrap-icons.min.css");

    /* Slightly larger base size for readability */
    html {{
        font-size: 14px;
    }}

    html, body, [data-testid="stAppViewContainer"] {{
        font-family: 'Inter', {FONT_FAMILY};
        background: var(--mi-bg, {THEME["background"]});
    }}

    [data-testid="stAppViewContainer"] {{
        background:
            radial-gradient(900px 320px at 90% -100px, var(--mi-accent-soft, #DBEAFE) 0%, transparent 70%),
            radial-gradient(700px 300px at -5% 110%, var(--mi-accent-soft, #DBEAFE) 0%, transparent 70%),
            var(--mi-bg, {THEME["background"]});
    }}

    /* Slim brand strip across the top of the page */
    [data-testid="stAppViewContainer"]::before {{
        content: "";
        position: fixed;
        inset: 0 0 auto 0;
        height: 3px;
        z-index: 1000;
        background: linear-gradient(90deg, #2563EB 0%, #0D9488 35%, #7C3AED 70%, #F97316 100%);
    }}

    [data-testid="stHeader"], [data-testid="stMain"] {{
        background: transparent;
    }}

    [data-testid="stMainBlockContainer"] {{
        max-width: none;
        padding: 2rem 1.75rem 2.5rem;
    }}

    /* Headings used by pages */
    [data-testid="stMainBlockContainer"] h3 {{
        margin-top: 0.4rem;
        padding-left: 0.6rem;
        border-left: 3px solid var(--accent, #2563EB);
        color: var(--mi-text, {THEME["text"]});
        font-size: 1.02rem;
        font-weight: 700;
    }}

    [data-testid="stMainBlockContainer"] h4 {{
        color: var(--mi-text-secondary, {THEME["text_secondary"]});
        font-size: 0.9rem;
        font-weight: 650;
    }}

    ::-webkit-scrollbar {{ width: 8px; height: 8px; }}
    ::-webkit-scrollbar-thumb {{ background: var(--mi-border, #CBD5E1); border-radius: 8px; }}
    ::-webkit-scrollbar-thumb:hover {{ background: var(--accent, #2563EB); }}

    /* ---------- Sidebar ---------- */

    section[data-testid="stSidebar"] {{
        background: var(--mi-sidebar, {THEME["side_top"]});
        border-right: 1px solid var(--mi-border, {THEME["border"]});
    }}

    [data-testid="stSidebar"] label,
    [data-testid="stSidebar"] p,
    [data-testid="stSidebar"] [data-testid="stMarkdownContainer"] {{
        color: var(--mi-sidebar-text, {THEME["side_text"]});
    }}

    [data-testid="stSidebar"] [data-testid="stCaptionContainer"] {{
        color: var(--mi-sidebar-muted, {THEME["side_muted"]});
        font-size: 0.64rem;
        font-weight: 700;
        letter-spacing: 0.14em;
        padding-left: 0.3rem;
    }}

    [data-testid="stSidebar"] hr {{
        border-color: var(--mi-border, {THEME["border"]});
    }}

    [data-testid="stSidebarCollapseButton"] button {{
        color: var(--mi-sidebar-muted, {THEME["side_muted"]});
    }}

    .sidebar-card {{
        position: relative;
        display: flex;
        align-items: center;
        gap: 0.7rem;
        overflow: hidden;
        padding: 0.8rem 0.9rem;
        margin: 0.3rem 0 1rem;
        border: 1px solid var(--mi-border, {THEME["border"]});
        border-radius: 14px;
        background: linear-gradient(135deg, var(--mi-surface, #FFFFFF) 0%, var(--mi-accent-soft, #DBEAFE) 190%);
        box-shadow: {THEME["card_shadow"]};
    }}

    .sidebar-card::after {{
        content: "";
        position: absolute;
        right: -30px;
        top: -40px;
        width: 110px;
        height: 110px;
        border-radius: 50%;
        background: var(--accent, #2563EB);
        opacity: 0.14;
        filter: blur(18px);
    }}

    .sidebar-mark {{
        display: grid;
        flex: 0 0 2.3rem;
        width: 2.3rem;
        height: 2.3rem;
        place-items: center;
        border-radius: 11px;
        color: #FFFFFF;
        background: linear-gradient(135deg, var(--accent, #2563EB), var(--accent-end, #38BDF8));
        box-shadow: 0 6px 14px var(--accent-shadow, rgba(37, 99, 235, 0.35));
        font-size: 1.05rem;
        z-index: 1;
    }}

    .sidebar-title {{
        color: var(--mi-text, {THEME["text"]});
        font-size: 1.5rem;
        font-weight: 800;
        letter-spacing: 0.03em;
        line-height: 1.2;
    }}

    .sidebar-tagline {{
        margin-top: 0.1rem;
        color: var(--mi-sidebar-muted, {THEME["side_muted"]});
        font-size: 1rem;
        letter-spacing: 0.02em;
    }}

    .sidebar-status {{
        display: flex;
        align-items: center;
        gap: 0.55rem;
        margin-top: 0.8rem;
        padding: 0.6rem 0.8rem;
        border: 1px solid var(--mi-border, {THEME["border"]});
        border-radius: 12px;
        background: var(--mi-surface, #FFFFFF);
        box-shadow: {THEME["card_shadow"]};
        color: var(--mi-sidebar-text, {THEME["side_text"]});
        font-size: 0.72rem;
    }}

    .sidebar-status b {{
        color: var(--mi-text, {THEME["text"]});
        font-weight: 650;
    }}

    .sidebar-status small {{
        display: block;
        color: var(--mi-sidebar-muted, {THEME["side_muted"]});
        font-size: 0.64rem;
    }}

    .status-dot {{
        flex: 0 0 auto;
        width: 0.55rem;
        height: 0.55rem;
        border-radius: 50%;
    }}

    .status-dot.open {{
        background: #22C55E;
        box-shadow: 0 0 0 3px rgba(34, 197, 94, 0.25);
        animation: pulse 2s infinite;
    }}

    .status-dot.closed {{
        background: #F43F5E;
        box-shadow: 0 0 0 3px rgba(244, 63, 94, 0.22);
    }}

    @keyframes pulse {{
        0%   {{ box-shadow: 0 0 0 0 rgba(34, 197, 94, 0.5); }}
        70%  {{ box-shadow: 0 0 0 7px rgba(34, 197, 94, 0); }}
        100% {{ box-shadow: 0 0 0 0 rgba(34, 197, 94, 0); }}
    }}

    /* ---------- Section hero header ---------- */

    .hero {{
        position: relative;
        display: flex;
        align-items: center;
        gap: 0.9rem;
        overflow: hidden;
        margin-bottom: 1.1rem;
        padding: 0.95rem 1.2rem;
        border-radius: 16px;
        color: var(--mi-text, {THEME["text"]});
        border: 1px solid var(--mi-border, {THEME["border"]});
        background: linear-gradient(100deg, var(--mi-accent-soft, #DBEAFE) 0%, var(--mi-surface, #FFFFFF) 62%);
        box-shadow: {THEME["card_shadow"]};
    }}

    .hero::before {{
        content: "";
        position: absolute;
        right: -50px;
        top: -80px;
        width: 240px;
        height: 240px;
        border-radius: 50%;
        background: var(--accent, #2563EB);
        opacity: 0.08;
    }}

    .hero::after {{
        content: "";
        position: absolute;
        right: 150px;
        bottom: -110px;
        width: 200px;
        height: 200px;
        border-radius: 50%;
        background: var(--accent-end, #38BDF8);
        opacity: 0.10;
    }}

    .hero-icon {{
        position: relative;
        z-index: 1;
        display: grid;
        flex: 0 0 2.5rem;
        width: 2.5rem;
        height: 2.5rem;
        place-items: center;
        border-radius: 12px;
        background: linear-gradient(135deg, var(--accent, #2563EB), var(--accent-end, #38BDF8));
        box-shadow: 0 6px 14px var(--accent-shadow, rgba(37, 99, 235, 0.3));
        font-size: 1.15rem;
    }}

    .hero-icon i {{
        color: #FFFFFF;
        line-height: 1;
    }}

    .hero-text {{
        position: relative;
        z-index: 1;
        flex: 1 1 auto;
        min-width: 0;
    }}

    .hero-title {{
        margin: 0;
        color: var(--accent-dark, {THEME["text"]});
        font-size: 1.12rem;
        font-weight: 750;
        letter-spacing: 0.05em;
        line-height: 1.25;
    }}

    .hero-sub {{
        margin: 0.15rem 0 0;
        color: var(--mi-text-secondary, {THEME["text_secondary"]});
        font-size: 0.78rem;
    }}

    .hero-chips {{
        position: relative;
        z-index: 1;
        display: flex;
        flex: 0 0 auto;
        gap: 0.4rem;
    }}

    .chip {{
        display: inline-flex;
        align-items: center;
        gap: 0.4rem;
        padding: 0.28rem 0.7rem;
        border: 1px solid var(--mi-border, {THEME["border"]});
        border-radius: 999px;
        color: var(--mi-text-secondary, {THEME["text_secondary"]});
        background: var(--mi-surface, #FFFFFF);
        font-size: 0.7rem;
        font-weight: 600;
        white-space: nowrap;
    }}

    .chip .status-dot {{
        width: 0.45rem;
        height: 0.45rem;
    }}

    /* ---------- Streamlit components ---------- */

    [data-testid="stMetric"] {{
        position: relative;
        overflow: hidden;
        padding: 0.8rem 1rem;
        border: 1px solid var(--mi-border, {THEME["border"]});
        border-radius: 14px;
        background: linear-gradient(160deg, var(--mi-surface, #FFFFFF) 55%, var(--mi-accent-soft, #DBEAFE) 220%);
        box-shadow: {THEME["card_shadow"]};
        transition: box-shadow 150ms ease, transform 150ms ease;
    }}

    [data-testid="stMetric"]::before {{
        content: "";
        position: absolute;
        inset: 0 0 auto 0;
        height: 3px;
        background: linear-gradient(90deg, var(--accent, #2563EB), var(--accent-end, #38BDF8));
    }}

    [data-testid="stMetric"]:hover {{
        transform: translateY(-2px);
        box-shadow: {THEME["card_shadow_hover"]};
    }}

    [data-testid="stMetricLabel"] {{
        color: var(--mi-text-secondary, {THEME["text_secondary"]});
        font-size: 0.74rem;
        font-weight: 600;
        letter-spacing: 0.02em;
    }}

    [data-testid="stMetricValue"] {{
        color: var(--mi-text, {THEME["text"]});
        font-size: 1.45rem;
        font-weight: 750;
    }}

    /* Pill tabs */
    .stTabs [data-baseweb="tab-list"] {{
        display: inline-flex;
        gap: 0.2rem;
        padding: 0.22rem;
        border: 1px solid var(--mi-border, {THEME["border"]});
        border-radius: 11px;
        background: var(--mi-surface, #FFFFFF);
    }}

    .stTabs [data-baseweb="tab"] {{
        height: auto;
        padding: 0.35rem 0.85rem;
        border-radius: 8px;
        color: var(--mi-text-secondary, {THEME["text_secondary"]});
        font-size: 0.8rem;
        font-weight: 600;
    }}

    .stTabs [aria-selected="true"] {{
        color: var(--accent-dark, #1E3A8A);
        background: var(--accent-soft, #DBEAFE);
    }}

    .stTabs [data-baseweb="tab-highlight"],
    .stTabs [data-baseweb="tab-border"] {{
        display: none;
    }}

    [data-testid="stDataFrame"], [data-testid="stTable"] {{
        overflow: hidden;
        border: 1px solid var(--mi-border, {THEME["border"]});
        border-radius: 12px;
        box-shadow: {THEME["card_shadow"]};
    }}

    /* ---------- Footer ---------- */

    .footer-card {{
        margin-top: 2.5rem;
        padding: 0.75rem;
        border-top: 1px solid var(--mi-border, {THEME["border"]});
        color: var(--mi-text-muted, {THEME["text_muted"]});
        text-align: center;
        font-size: 0.7rem;
    }}

    .footer-card b {{
        color: var(--accent, #2563EB);
        font-weight: 700;
    }}

    @media (max-width: 760px) {{
        [data-testid="stMainBlockContainer"] {{
            padding: 1.5rem 0.9rem 2rem;
        }}

        .hero {{
            padding: 0.8rem 0.9rem;
        }}

        .hero-chips {{
            display: none;
        }}
    }}

    @media (prefers-reduced-motion: reduce) {{
        * {{
            transition: none !important;
            animation: none !important;
        }}
    }}
    </style>
    """

# ============================================================================
# PAGE CONFIGURATION
# ============================================================================

def setup_page():

    st.set_page_config(
        page_title="Analytics Platform",
        page_icon=":material/monitoring:",
        layout="wide",
        initial_sidebar_state="collapsed"
    )

    theme_type = getattr(st.context.theme, "type", "light")
    st.html(css_variables(theme_type))
    st.html(get_app_css())
    apply_widget_styles()

# ============================================================================
# SESSION STATE
# ============================================================================

def initialize_session_state():

    defaults = {
        "current_menu": "home",
        "current_operation": None,
    }

    for key, value in defaults.items():
        st.session_state.setdefault(key, value)

# ============================================================================
# SECTION HEADER
# ============================================================================

def _icon_html(icon):
    """Bootstrap icon name (e.g. 'graph-up-arrow') or an emoji."""
    icon = str(icon)
    if icon.isascii() and icon.replace("-", "").isalnum():
        return f'<i class="bi bi-{escape(icon)}"></i>'
    return escape(icon)


def render_section_header(
    title,
    subtitle=None,
    icon="graph-up-arrow"
):

    safe_title = escape(str(title))
    safe_subtitle = escape(str(subtitle)) if subtitle else ""
    safe_icon = _icon_html(icon)

    is_open, now = get_market_status()
    status_cls = "open" if is_open else "closed"
    status_txt = "NSE Open" if is_open else "NSE Closed"
    stamp = now.strftime("%a, %d %b %Y · %H:%M IST")

    st.html(f"""
        <div class="hero">
            <div class="hero-icon">{safe_icon}</div>
            <div class="hero-text">
                <div class="hero-title" role="heading" aria-level="2">{safe_title}</div>
                <div class="hero-sub">{safe_subtitle}</div>
            </div>
            <div class="hero-chips">
                <span class="chip"><span class="status-dot {status_cls}"></span>{status_txt}</span>
                <span class="chip"><i class="bi bi-calendar3"></i>{stamp}</span>
            </div>
        </div>
    """)

# ============================================================================
# SIDEBAR HEADER / STATUS
# ============================================================================

def render_sidebar_header():

    st.html("""
        <div class="sidebar-card">
            <div class="sidebar-mark"><i class="bi bi-graph-up-arrow"></i></div>
            <div>
                <div class="sidebar-title">Analytics</div>
                <div class="sidebar-tagline">Markets · Signals · Insights</div>
            </div>
        </div>
    """)


def render_sidebar_status():

    is_open, now = get_market_status()
    status_cls = "open" if is_open else "closed"
    status_txt = "Market open" if is_open else "Market closed"

    st.html(f"""
        <div class="sidebar-status">
            <span class="status-dot {status_cls}"></span>
            <div>
                <b>{status_txt}</b>
                <small>NSE · {now.strftime('%H:%M')} IST</small>
            </div>
        </div>
    """)

# ============================================================================
# CONTENT ROUTING
# ============================================================================

def render_content_box(menu):

    if menu == "home":
        from operations.home_dashboard.home_view import handle_home_operations
        handle_home_operations()

    elif menu == "symbol_operations":
        render_section_header(
            "Equity Overview",
            "International market trends and correlations",
            "globe"
        )
        from operations.ops_symbols.symbols_ops import handle_symbols_operations
        handle_symbols_operations()

    # elif menu == "india_equity":
    #     render_section_header(
    #         "INDIA EQUITY",
    #         "Indian stock market analysis and portfolio tracking",
    #         "bar-chart-fill"
    #     )
    #     from operations.main_dashboard.equity_view import equity_view
    #     equity_view(asset_key="yahoo_india_equity", region_prefix="india")

    # elif menu == "usa_equity":
    #     render_section_header(
    #         "USA EQUITY",
    #         "US stock market analysis and portfolio tracking",
    #         "currency-dollar"
    #     )
    #     from operations.main_dashboard.equity_view import equity_view
    #     equity_view(asset_key="yahoo_usa_equity", region_prefix="usa")

    elif menu == "nse_index_overview":
        render_section_header(
            "INDEX TRACKING",
            "India's national stock exchange indices",
            "graph-up-arrow"
        )
        from operations.ops_nse.nse_ops import handle_index_overview_operations
        handle_index_overview_operations()

    elif menu == "chart_operations":
        from operations.ops_charts.chart_ops import render_chart_operations
        render_chart_operations()

    elif menu == "signal_operations":
        render_section_header(
            "SCANNER SIGNALS",
            "Signals generated by automated scanners",
            "graph-up-arrow"
        )
        from operations.ops_signals.signals_ops import handle_signals_operations
        handle_signals_operations()
    
    elif menu == "scanner_operations":
        render_section_header(
            "TRADE SIGNALS",
            "Automated trading signal detection",
            "search"
        )
        from operations.ops_scanners.scanner_ops import handle_scanner_operations
        handle_scanner_operations()

    elif menu == "strategy_operations":
        render_section_header(
            "STRATEGY ENGINE",
            "Test and validate trading strategies",
            "cpu"
        )
        from operations.ops_strategy.strategy_ops import handle_strategy_operations
        handle_strategy_operations()

    elif menu == "admin_operations":
        render_section_header(
            "SYSTEM SETTINGS",
            "Configuration and system management",
            "gear-fill"
        )
        from operations.ops_admin.admin_ops import handle_admin_operations
        handle_admin_operations()

    else:
        st.warning(f"Unknown application section: {escape(str(menu))}")


# ============================================================================
# FOOTER
# ============================================================================

def render_footer():

    year = datetime.now().year

    st.html(f"""
        <div class="footer-card">
            © {year} <b>Analytics Platform</b>
            &nbsp;·&nbsp; Market Intelligence • Trading Analytics • Strategy Research
        </div>
    """)


# ============================================================================
# MAIN APPLICATION
# ============================================================================

def main():
    setup_page()
    initialize_session_state()
    run_navigation(render_content_box, render_sidebar_header, render_sidebar_status)
    render_footer()


# ============================================================================
# APPLICATION ENTRY POINT
# ============================================================================

if __name__ == "__main__":
    main()