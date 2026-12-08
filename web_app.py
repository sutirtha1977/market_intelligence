# web_app_v2.py  (Option B: pastel mesh background, bold full-color banner, pill buttons)

import streamlit as st
from streamlit_option_menu import option_menu
from html import escape
from datetime import datetime, time
from zoneinfo import ZoneInfo

from core.styles import (
    CARD_SHADOW,
    CARD_SHADOW_HOVER,
    COLOR_MAP,
    FONT_FAMILY,
)


# ============================================================================
# THEME HELPERS
# ============================================================================

def color(key, fallback):
    """Safely retrieve a color from core.styles.COLOR_MAP."""
    return COLOR_MAP.get(key, fallback)


THEME = {
    "background": color("app-bg", "#F1F5F9"),
    "surface": color("gray-0", "#FFFFFF"),
    "primary": color("blue-60", "#2563EB"),
    "text": color("text-primary", "#0F172A"),
    "text_secondary": color("text-secondary", "#475569"),
    "text_muted": color("text-muted", "#94A3B8"),
    "border": color("border-light", "#E2E8F0"),
    "card_shadow": CARD_SHADOW,
    "card_shadow_hover": CARD_SHADOW_HOVER,
    "up": color("bullish", "#16A34A"),
    "up_bg": color("bullish-bg", "#DCFCE7"),
    "down": color("bearish", "#DC2626"),
    "down_bg": color("bearish-bg", "#FEE2E2"),
    # light sidebar palette
    "side_top": "#FFFFFF",
    "side_mid": color("gray-5", "#F8FAFC"),
    "side_bottom": "#EEF2FF",
    "side_text": color("text-secondary", "#475569"),
    "side_muted": color("text-muted", "#94A3B8"),
}

# Each section gets its own accent: (main, dark, soft tint, gradient end)
SECTION_ACCENTS = {
    "home":                   ("#4F46E5", "#312E81", "#E0E7FF", "#A855F7"),
    "global_overview":        ("#0891B2", "#164E63", "#CFFAFE", "#22D3EE"),
    "usa_equity":             ("#E11D48", "#9F1239", "#FFE4E6", "#FB7185"),
    "india_equity":           (color("blue-60", "#2563EB"),   color("blue-80", "#1E3A8A"),     "#DBEAFE", "#06B6D4"),
    "nse_index_overview":     (color("teal-50", "#0D9488"),   color("teal-90", "#134E4A"),     "#CCFBF1", "#22C55E"),
    "derivative_dashboard":   (color("orange-70", "#EA580C"), color("orange-90", "#9A3412"),   "#FFEDD5", "#FACC15"),
    "signal_operations":      ("#DB2777", "#831843", "#FCE7F3", "#F97316"),
    "scanner_operations":     (color("green-70", "#16A34A"),  color("green-90", "#14532D"),    "#DCFCE7", "#14B8A6"),
    "backtesting_operations": (color("yellow-70", "#D97706"), color("yellow-90", "#92400E"),   "#FEF3C7", "#FACC15"),
    "playground":             (color("violet-70", "#7C3AED"), color("violet-90", "#4C1D95"),   "#EDE9FE", "#3B82F6"),
    "admin_operations":       (color("gray-70", "#475569"),   color("gray-90", "#0F172A"),     "#E2E8F0", "#64748B"),
}


def get_accent(menu):
    return SECTION_ACCENTS.get(menu, SECTION_ACCENTS["india_equity"])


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
# OPTIONAL HTML HELPERS FOR YOUR PAGES
# ============================================================================

def pill(text, tone="neutral"):
    """Small colored badge. tone: up | down | neutral | info"""
    return f'<span class="pill pill-{escape(tone)}">{escape(str(text))}</span>'


def kpi_card(label, value, delta=None, tone="neutral", icon="activity"):
    """
    Terminal-style KPI tile. Use with st.html(kpi_card(...)).
    tone: up | down | neutral  (colors the delta pill and the left bar)
    """
    delta_html = pill(delta, tone) if delta not in (None, "") else ""
    return f"""
        <div class="kpi kpi-{escape(tone)}">
            <div class="kpi-top">
                <span class="kpi-label">{escape(str(label))}</span>
                <i class="bi bi-{escape(icon)}"></i>
            </div>
            <div class="kpi-value">{escape(str(value))}</div>
            <div class="kpi-delta">{delta_html}</div>
        </div>
    """


# ============================================================================
# GLOBAL CSS
# ============================================================================

def get_app_css():

    return f"""
    <style>
    @import url("https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap");
    @import url("https://cdnjs.cloudflare.com/ajax/libs/bootstrap-icons/1.11.3/font/bootstrap-icons.min.css");

    html {{
        font-size: 14px;
    }}

    html, body, [data-testid="stAppViewContainer"] {{
        font-family: 'Inter', {FONT_FAMILY};
        font-feature-settings: "tnum" 1, "cv11" 1;
        background: {THEME["background"]};
    }}

    /* Pastel mesh background: blue / pink / teal / amber blobs */
    [data-testid="stAppViewContainer"] {{
        background:
            radial-gradient(620px 360px at 100% 0%,   rgba(99, 102, 241, 0.16) 0%, transparent 70%),
            radial-gradient(560px 340px at 0% 8%,     rgba(6, 182, 212, 0.13) 0%, transparent 70%),
            radial-gradient(600px 380px at 85% 100%,  rgba(236, 72, 153, 0.12) 0%, transparent 70%),
            radial-gradient(520px 320px at 10% 100%,  rgba(245, 158, 11, 0.11) 0%, transparent 70%),
            #F8FAFF;
    }}

    [data-testid="stAppViewContainer"]::before {{
        content: "";
        position: fixed;
        inset: 0 0 auto 0;
        height: 3px;
        z-index: 1000;
        background: linear-gradient(90deg, #6366F1, #06B6D4, #22C55E, #F59E0B, #EC4899);
    }}

    [data-testid="stHeader"], [data-testid="stMain"] {{
        background: transparent;
    }}

    [data-testid="stMainBlockContainer"] {{
        max-width: 1480px;
        padding: 2rem 1.75rem 2.5rem;
    }}

    [data-testid="stMainBlockContainer"] h1 {{
        color: {THEME["text"]};
        font-size: 1.5rem;
        font-weight: 800;
        letter-spacing: -0.01em;
    }}

    [data-testid="stMainBlockContainer"] h2 {{
        color: {THEME["text"]};
        font-size: 1.2rem;
        font-weight: 750;
    }}

    /* Sub-headings: colored dot + text */
    [data-testid="stMainBlockContainer"] h3 {{
        display: flex;
        align-items: center;
        gap: 0.5rem;
        color: {THEME["text"]};
        font-size: 1.02rem;
        font-weight: 750;
    }}

    [data-testid="stMainBlockContainer"] h3::before {{
        content: "";
        flex: 0 0 auto;
        width: 0.55rem;
        height: 0.55rem;
        border-radius: 50%;
        background: linear-gradient(135deg, var(--accent, #2563EB), var(--accent-end, #38BDF8));
        box-shadow: 0 0 0 4px var(--accent-soft, #DBEAFE);
    }}

    [data-testid="stMainBlockContainer"] h4 {{
        color: {THEME["text_secondary"]};
        font-size: 0.9rem;
        font-weight: 650;
    }}

    ::-webkit-scrollbar {{ width: 8px; height: 8px; }}
    ::-webkit-scrollbar-thumb {{ background: #CBD5E1; border-radius: 8px; }}
    ::-webkit-scrollbar-thumb:hover {{ background: var(--accent, #2563EB); }}

    /* ---------- Sidebar (frosted light) ---------- */

    section[data-testid="stSidebar"] {{
        background: rgba(255, 255, 255, 0.82);
        backdrop-filter: blur(14px);
        border-right: 1px solid {THEME["border"]};
    }}

    [data-testid="stSidebar"] label,
    [data-testid="stSidebar"] p,
    [data-testid="stSidebar"] [data-testid="stMarkdownContainer"] {{
        color: {THEME["side_text"]};
    }}

    [data-testid="stSidebar"] [data-testid="stCaptionContainer"] {{
        color: {THEME["side_muted"]};
        font-size: 0.64rem;
        font-weight: 700;
        letter-spacing: 0.14em;
        padding-left: 0.3rem;
    }}

    [data-testid="stSidebar"] hr {{
        border-color: {THEME["border"]};
    }}

    .sidebar-card {{
        display: flex;
        align-items: center;
        gap: 0.7rem;
        padding: 0.7rem 0.4rem 1rem;
        margin: 0.3rem 0 0.8rem;
        border-bottom: 1px dashed {THEME["border"]};
    }}

    .sidebar-mark {{
        display: grid;
        flex: 0 0 3.1rem;
        width: 3.1rem;
        height: 3.1rem;
        place-items: center;
        border-radius: 50%;
        color: #FFFFFF;
        background: conic-gradient(from 210deg, #6366F1, #06B6D4, #22C55E, #F59E0B, #EC4899, #6366F1);
        box-shadow: 0 6px 16px rgba(99, 102, 241, 0.35);
        font-size: 1.4rem;
    }}

    .sidebar-mark i {{
        display: grid;
        place-items: center;
        width: 1.75rem;
        height: 1.75rem;
        border-radius: 50%;
        background: rgba(15, 23, 42, 0.35);
    }}

    .sidebar-title {{
        color: {THEME["text"]};
        font-size: 1.55rem;
        font-weight: 800;
        letter-spacing: 0.02em;
        line-height: 1.2;
    }}

    .sidebar-tagline {{
        margin-top: 0.1rem;
        color: {THEME["side_muted"]};
        font-size: 0.78rem;
    }}

    .sidebar-status {{
        display: flex;
        align-items: center;
        gap: 0.55rem;
        margin-top: 0.8rem;
        padding: 0.6rem 0.8rem;
        border-radius: 12px;
        background: linear-gradient(135deg, var(--accent-soft, #DBEAFE), #FFFFFF);
        color: {THEME["side_text"]};
        font-size: 0.72rem;
    }}

    .sidebar-status b {{
        color: {THEME["text"]};
        font-weight: 650;
    }}

    .sidebar-status small {{
        display: block;
        color: {THEME["side_muted"]};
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

    /* ---------- Section hero: bold full-color banner ---------- */

    .hero {{
        position: relative;
        display: flex;
        align-items: center;
        gap: 1.1rem;
        overflow: hidden;
        margin-bottom: 1.1rem;
        padding: 1.3rem 1.5rem;
        border-radius: 18px;
        color: #FFFFFF;
        background:
            radial-gradient(420px 160px at 100% 0%, rgba(255, 255, 255, 0.28) 0%, transparent 70%),
            linear-gradient(110deg, var(--accent-dark, #1E3A8A) 0%, var(--accent, #2563EB) 50%, var(--accent-end, #38BDF8) 115%);
        box-shadow: 0 14px 28px -12px var(--accent-shadow, rgba(37, 99, 235, 0.5));
    }}

    .hero-spark {{
        position: absolute;
        right: 1.2rem;
        bottom: 0;
        width: 320px;
        height: 78px;
        color: #FFFFFF;
        opacity: 0.45;
        pointer-events: none;
    }}

    .hero-icon {{
        position: relative;
        z-index: 1;
        display: grid;
        flex: 0 0 3.4rem;
        width: 3.4rem;
        height: 3.4rem;
        place-items: center;
        border: 1px solid rgba(255, 255, 255, 0.35);
        border-radius: 14px;
        background: rgba(255, 255, 255, 0.2);
        font-size: 1.5rem;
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
        color: #FFFFFF;
        font-size: 1.75rem;
        font-weight: 800;
        letter-spacing: 0.07em;
        line-height: 1.2;
    }}

    .hero-sub {{
        margin: 0.15rem 0 0;
        color: rgba(255, 255, 255, 0.85);
        font-size: 0.95rem;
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
        border: 1px solid rgba(255, 255, 255, 0.35);
        border-radius: 999px;
        color: #FFFFFF;
        background: rgba(255, 255, 255, 0.18);
        font-size: 0.78rem;
        font-weight: 600;
        white-space: nowrap;
    }}

    .chip .status-dot {{
        width: 0.45rem;
        height: 0.45rem;
    }}

    /* ---------- Badges + KPI tiles ---------- */

    .pill {{
        display: inline-flex;
        align-items: center;
        padding: 0.12rem 0.5rem;
        border-radius: 999px;
        font-size: 0.7rem;
        font-weight: 700;
        font-variant-numeric: tabular-nums;
    }}

    .pill-up      {{ color: {THEME["up"]};   background: {THEME["up_bg"]}; }}
    .pill-down    {{ color: {THEME["down"]}; background: {THEME["down_bg"]}; }}
    .pill-neutral {{ color: {THEME["text_secondary"]}; background: #F1F5F9; }}
    .pill-info    {{ color: var(--accent-dark, #1E3A8A); background: var(--accent-soft, #DBEAFE); }}

    .kpi {{
        position: relative;
        overflow: hidden;
        padding: 0.95rem 1.05rem 0.8rem;
        border: 1px solid #FFFFFF;
        border-radius: 16px;
        background: rgba(255, 255, 255, 0.9);
        box-shadow: 0 10px 24px -14px var(--accent-shadow, rgba(37, 99, 235, 0.45)), 0 1px 0 rgba(15, 23, 42, 0.04);
        transition: transform 150ms ease, box-shadow 150ms ease;
    }}

    .kpi::before {{
        content: "";
        position: absolute;
        inset: 0 0 auto 0;
        height: 4px;
        background: linear-gradient(90deg, var(--accent, #2563EB), var(--accent-end, #38BDF8));
    }}

    .kpi-up::before   {{ background: linear-gradient(90deg, #22C55E, #14B8A6); }}
    .kpi-down::before {{ background: linear-gradient(90deg, #EF4444, #F97316); }}

    .kpi:hover {{
        transform: translateY(-3px);
    }}

    .kpi-top {{
        display: flex;
        align-items: center;
        justify-content: space-between;
        color: var(--accent, #2563EB);
    }}

    .kpi-label {{
        color: {THEME["text_secondary"]};
        font-size: 0.72rem;
        font-weight: 650;
        letter-spacing: 0.04em;
        text-transform: uppercase;
    }}

    .kpi-value {{
        margin: 0.25rem 0 0.2rem;
        color: {THEME["text"]};
        font-size: 1.55rem;
        font-weight: 800;
        letter-spacing: -0.01em;
    }}

    /* ---------- Streamlit components ---------- */

    .stButton > button, .stDownloadButton > button {{
        padding: 0.38rem 1rem;
        border: 0;
        border-radius: 999px;
        color: #FFFFFF;
        background: linear-gradient(135deg, var(--accent, #2563EB), var(--accent-end, #38BDF8));
        box-shadow: 0 6px 14px -4px var(--accent-shadow, rgba(37, 99, 235, 0.4));
        font-size: 0.8rem;
        font-weight: 650;
        transition: transform 120ms ease, box-shadow 120ms ease, filter 120ms ease;
    }}

    .stButton > button:hover, .stDownloadButton > button:hover {{
        color: #FFFFFF;
        filter: brightness(1.08);
        transform: translateY(-1px);
    }}

    .stButton > button:focus-visible {{
        outline: 3px solid var(--accent-soft, #DBEAFE);
        outline-offset: 2px;
    }}

    [data-testid="stMetric"] {{
        position: relative;
        overflow: hidden;
        padding: 0.95rem 1.05rem 0.8rem;
        border: 1px solid #FFFFFF;
        border-radius: 16px;
        background: rgba(255, 255, 255, 0.9);
        box-shadow: 0 10px 24px -14px var(--accent-shadow, rgba(37, 99, 235, 0.45)), 0 1px 0 rgba(15, 23, 42, 0.04);
        transition: transform 150ms ease;
    }}

    [data-testid="stMetric"]::before {{
        content: "";
        position: absolute;
        inset: 0 0 auto 0;
        height: 4px;
        background: linear-gradient(90deg, var(--accent, #2563EB), var(--accent-end, #38BDF8));
    }}

    [data-testid="stMetric"]:hover {{
        transform: translateY(-3px);
    }}

    [data-testid="stMetricLabel"] {{
        color: {THEME["text_secondary"]};
        font-size: 0.72rem;
        font-weight: 650;
        letter-spacing: 0.04em;
        text-transform: uppercase;
    }}

    [data-testid="stMetricValue"] {{
        color: {THEME["text"]};
        font-size: 1.55rem;
        font-weight: 800;
        letter-spacing: -0.01em;
    }}

    [data-testid="stMetricDelta"] {{
        font-size: 0.78rem;
        font-weight: 700;
    }}

    /* Underline tabs with a colored thick indicator */
    .stTabs [data-baseweb="tab-list"] {{
        gap: 0.4rem;
        border-bottom: 2px solid {THEME["border"]};
    }}

    .stTabs [data-baseweb="tab"] {{
        height: auto;
        padding: 0.45rem 0.9rem;
        border-radius: 10px 10px 0 0;
        color: {THEME["text_secondary"]};
        font-size: 0.82rem;
        font-weight: 650;
    }}

    .stTabs [aria-selected="true"] {{
        color: var(--accent-dark, #1E3A8A);
        background: linear-gradient(180deg, transparent 0%, var(--accent-soft, #DBEAFE) 100%);
    }}

    .stTabs [data-baseweb="tab-highlight"] {{
        height: 3px;
        border-radius: 3px;
        background: linear-gradient(90deg, var(--accent, #2563EB), var(--accent-end, #38BDF8));
    }}

    [data-testid="stDataFrame"], [data-testid="stTable"] {{
        overflow: hidden;
        border: 1px solid #FFFFFF;
        border-radius: 14px;
        background: #FFFFFF;
        box-shadow: 0 10px 24px -16px rgba(15, 23, 42, 0.35);
    }}

    [data-testid="stExpander"] {{
        overflow: hidden;
        border: 1px solid #FFFFFF;
        border-radius: 14px;
        background: rgba(255, 255, 255, 0.9);
        box-shadow: 0 10px 24px -16px rgba(15, 23, 42, 0.35);
    }}

    [data-testid="stAlert"] {{
        border-radius: 12px;
    }}

    [data-baseweb="input"], [data-baseweb="select"] > div {{
        border-radius: 10px;
    }}

    [data-baseweb="input"]:focus-within, [data-baseweb="select"]:focus-within {{
        border-color: var(--accent, #2563EB);
        box-shadow: 0 0 0 3px var(--accent-soft, #DBEAFE);
    }}

    .footer-card {{
        margin-top: 2.5rem;
        padding: 0.75rem;
        border-top: 1px solid {THEME["border"]};
        color: {THEME["text_muted"]};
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

        .hero-chips, .hero-spark {{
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


def get_accent_css(menu):
    """CSS variables that recolor the page for the active section."""

    main, dark, soft, end = get_accent(menu)
    shadow = main.lstrip("#")
    r, g, b = (int(shadow[i:i + 2], 16) for i in (0, 2, 4))

    return f"""
    <style>
    :root {{
        --accent: {main};
        --accent-dark: {dark};
        --accent-soft: {soft};
        --accent-end: {end};
        --accent-shadow: rgba({r}, {g}, {b}, 0.35);
    }}
    </style>
    """


# ============================================================================
# PAGE CONFIGURATION
# ============================================================================

def setup_page():

    st.set_page_config(
        page_title="Analytics Platform",
        page_icon="📊",
        layout="wide",
        initial_sidebar_state="expanded"
    )

    st.html(get_app_css())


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


def handle_menu_change(selected_menu):

    if selected_menu and st.session_state.current_menu != selected_menu:

        st.session_state.current_menu = selected_menu
        st.session_state.current_operation = None

        # Rerun so the accent color and sidebar highlight match the new section
        st.rerun()


# ============================================================================
# SECTION HEADER
# ============================================================================

# Decorative sparkline (purely visual, no data)
HERO_SPARK = """
<svg class="hero-spark" viewBox="0 0 260 64" preserveAspectRatio="none" aria-hidden="true">
  <path d="M0,50 L22,44 L44,48 L66,34 L88,38 L110,24 L132,30 L154,16 L176,22 L198,10 L220,16 L260,4 L260,64 L0,64 Z"
        fill="currentColor" opacity="0.12"/>
  <polyline points="0,50 22,44 44,48 66,34 88,38 110,24 132,30 154,16 176,22 198,10 220,16 260,4"
            fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/>
</svg>
"""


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
            {HERO_SPARK}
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
# SIDEBAR NAVIGATION
# ============================================================================

def render_sidebar_menu():

    menu_options = [
        "Home",
        # "Global Trends",
        # "INDIA Equity",
        # "USA Equity",
        "NSE Indices",
        "Scanner Signals",
        "Scanners",
        "Strategy Builder",
        "System Admin",
    ]

    icons = [
        "house-fill",
        # "globe",
        # "bar-chart-fill",
        # "currency-dollar",
        "graph-up-arrow",
        "clock-history",
        "search-heart-fill",
        "cpu-fill",
        "gear-fill",
    ]

    menu_map = {
        "Home": "home",
        # "Global Trends": "global_overview",
        # "INDIA Equity": "india_equity",
        # "USA Equity": "usa_equity",
        "NSE Indices": "nse_index_overview",
        "Scanner Signals": "signal_operations",
        "Scanners": "scanner_operations",
        "Strategy Builder": "playground",
        "System Admin": "admin_operations",
    }

    current_menu = st.session_state.current_menu
    accent, accent_dark, accent_soft, accent_end = get_accent(current_menu)

    reverse_menu_map = {
        value: key for key, value in menu_map.items()
    }

    default_option = reverse_menu_map.get(
        current_menu,
        "Home"
    )

    default_index = menu_options.index(default_option)

    with st.sidebar:

        render_sidebar_header()

        st.caption("NAVIGATION")

        menu_choice = option_menu(
            menu_title=None,
            options=menu_options,
            icons=icons,
            default_index=default_index,
            orientation="vertical",
            key="main_navigation",

            styles={

                "container": {
                    "padding": "0.2rem 0",
                    "background-color": "transparent",
                },

                "icon": {
                    "font-size": "15px",
                    "color": "inherit",
                },

                "nav-link": {
                    "font-size": "14px",
                    "font-weight": "500",
                    "color": THEME["side_text"],
                    "text-align": "left",
                    "margin": "3px 0",
                    "padding": "9px 12px",
                    "border-radius": "10px",
                    "background-color": "transparent",
                    "--hover-color": accent_soft,
                },

                "nav-link-selected": {
                    "background": f"linear-gradient(135deg, {accent}, {accent_end})",
                    "color": "#FFFFFF",
                    "font-weight": "600",
                    "box-shadow": f"0 6px 16px {accent}59",
                },
            }
        )

        render_sidebar_status()

    return menu_map.get(menu_choice, "home")


# ============================================================================
# CONTENT ROUTING
# ============================================================================

def render_content_box(menu):

    if menu == "home":
        render_section_header(
            "MARKET OVERVIEW",
            "Real-time market insights and performance analytics",
            "graph-up-arrow"
        )
        from operations.home_dashboard.home_view import handle_home_operations
        handle_home_operations()

    # elif menu == "global_overview":
    #     render_section_header(
    #         "GLOBAL TRENDS",
    #         "International market trends and correlations",
    #         "globe"
    #     )
    #     from operations.global_dashboard.global_overview_ops import handle_dashboard_ops
    #     handle_dashboard_ops()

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

    elif menu == "signal_operations":
        render_section_header(
            "SCANNER SIGNALS",
            "Signals generated by automated scanners",
            "clock-history"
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

    elif menu == "playground":
        render_section_header(
            "STRATEGY BUILDER",
            "Experiment with custom strategies",
            "cpu"
        )
        from operations.ops_strategy.strategy_ops import handle_scanner_backtest_operations
        handle_scanner_backtest_operations()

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

    selected_menu = render_sidebar_menu()

    handle_menu_change(selected_menu)

    # Accent variables for the active section (must come after menu handling)
    st.html(get_accent_css(st.session_state.current_menu))

    render_content_box(
        st.session_state.current_menu
    )

    render_footer()


# ============================================================================
# APPLICATION ENTRY POINT
# ============================================================================

if __name__ == "__main__":
    main()