# core/navigation.py
"""Sidebar navigation for the market intelligence app.

Public contract (unchanged):
    run_navigation(render, sidebar_header, sidebar_status)
    st.session_state.current_menu / current_operation
Menu keys match render_content_box() in app.py.

Design: dark sidebar, one colour per page (tinted icon tile) and per group
(heading dot). The active page gets a colour-washed highlight with an accent bar.
"""
from __future__ import annotations

import html

import streamlit as st

from core.styles import COLOR_MAP, get_accent_css

# (menu key, label, Material icon). Keys match render_content_box() in app.py.
GROUPS = {
    "Markets": [
        ("home", "Market Overview", "dashboard"),
        ("symbol_operations", "Equity Overview", "candlestick_chart"),
        ("nse_index_overview", "NSE Indices", "monitoring"),
        ("chart_operations", "TradingView Charts", "show_chart"),
    ],
    "Research": [
        ("signal_operations", "Scanner Signals", "notifications"),
        ("scanner_operations", "Scanners", "radar"),
        ("strategy_operations", "Strategy Engine", "science"),
    ],
    "System": [("admin_operations", "System Admin", "settings")],
}

SIDEBAR_STYLE = "dark"  # "dark" (default) or "light"
SHOW_BREADCRUMB = False  # "Research / Scanners" line above each page

def _c(name: str, fallback: str = "#2563EB") -> str:
    """Look a colour up in the shared COLOR_MAP (core/styles.py)."""
    return COLOR_MAP.get(name, fallback)


# COLOR_MAP names, so the sidebar follows the app's palette. Page colours tint
# the icon tile and the active highlight; group colours are the heading dots.
_PAGE_COLOR_NAMES = {
    "home": "blue-60", "symbol_operations": "teal-50", "nse_index_overview": "cyan-70",
    "chart_operations": "green-70",
    "signal_operations": "rose-500", "scanner_operations": "green-70",
    "strategy_operations": "violet-70", "admin_operations": "orange-70",
}
_GROUP_COLOR_NAMES = {"Markets": "blue-50", "Research": "violet-50", "System": "orange-50"}

_COLORS = {k: _c(v) for k, v in _PAGE_COLOR_NAMES.items()}
_GROUP_COLORS = {k: _c(v) for k, v in _GROUP_COLOR_NAMES.items()}

_THEMES = {
    "light": {
        "bg": _c("gray-5"), "border": _c("gray-20"), "text": _c("gray-70"),
        "text-strong": _c("gray-90"), "muted": _c("gray-50"), "hover": _c("gray-10"),
        "active-bg": _c("gray-0"), "active-shadow": "0 1px 3px rgba(17,24,39,.10)",
        "card": _c("gray-0"),
    },
    "dark": {
        "bg": _c("sidebar-bg"), "border": _c("border-dark"), "text": _c("text-sidebar"),
        "text-strong": _c("text-sidebar-active"), "muted": _c("gray-50"),
        "hover": _c("sidebar-hover"), "active-bg": _c("sidebar-hover"),
        "active-shadow": "none", "card": _c("gray-80"),
    },
}

_S = 'section[data-testid="stSidebar"]'
_LINK = f'{_S} a[data-testid="stPageLink-NavLink"]'
_ICON = '[data-testid="stIconMaterial"]'


def _css(theme: str) -> str:
    active_bg = ("linear-gradient(90deg,var(--c-mid),var(--c-soft) 70%,transparent)"
                 if theme == "dark" else "var(--nav-active-bg)")
    tokens = ";".join(f"--nav-{k}:{v}" for k, v in _THEMES[theme].items())
    accents = "".join(
        f"{_S} .st-key-nav_{k},{_S} .st-key-nav_{k}__active{{--c:{c};--c-soft:{c}26;--c-mid:{c}59}}"
        for k, c in _COLORS.items()
    )
    return f"""<style>
{_S}{{{tokens};background:var(--nav-bg)!important;border-right:1px solid var(--nav-border)!important}}
{accents}
{_S} [data-testid="stVerticalBlock"]{{gap:.15rem}}

/* group headings: own element, painted above the items so an active card can never cover them */
{_S} [data-testid="stElementContainer"]:has(.nav-group){{position:relative;z-index:5;margin-bottom:6px}}
{_S} .nav-group{{display:flex;align-items:center;gap:8px;color:var(--nav-muted);font-size:13px;
  font-weight:600;line-height:1.2;padding:20px 12px 6px;background:var(--nav-bg)}}
{_S} .nav-group::before{{content:"";width:8px;height:8px;border-radius:50%;background:var(--g)}}
{_S} .nav-group.first{{padding-top:20px}}

/* items: every icon sits in a tile tinted with its page colour */
{_LINK}{{padding:8px 12px;border-radius:10px;gap:12px;background:transparent;
  transition:background .12s ease,box-shadow .12s ease}}
{_LINK} *{{color:var(--nav-text)!important;font-size:16px;font-weight:500}}
{_LINK} {_ICON}{{color:var(--c)!important;background:var(--c-soft);border-radius:8px;
  padding:5px;font-size:20px!important}}
{_LINK}:hover{{background:var(--nav-hover)}}
{_LINK}:hover *{{color:var(--nav-text-strong)!important}}
{_LINK}:focus-visible{{outline:2px solid var(--c,#818CF8);outline-offset:2px}}

/* active item */
{_S} [class*="__active"] a{{background:{active_bg}!important;
  box-shadow:inset 3px 0 0 var(--c),var(--nav-active-shadow)}}
{_S} [class*="__active"] a *{{color:var(--nav-text-strong)!important;font-weight:600}}
{_S} [class*="__active"] a {_ICON}{{color:#FFFFFF!important;background:var(--c)}}

/* header + status cards from app.py */
{_S} .sidebar-card{{background:transparent!important;border:0!important;box-shadow:none!important;
  border-bottom:1px solid var(--nav-border)!important;border-radius:0!important;padding:4px 4px 16px;margin:0}}
{_S} .sidebar-card::after{{display:none}}
{_S} .sidebar-title{{color:var(--nav-text-strong)!important}}
{_S} .sidebar-tagline{{color:var(--nav-muted)!important}}
{_S} .sidebar-status{{background:var(--nav-card)!important;border-color:var(--nav-border)!important;
  box-shadow:none!important;color:var(--nav-text);margin-top:24px}}
{_S} .sidebar-status b{{color:var(--nav-text-strong)}}
{_S} button{{color:var(--nav-text)!important}}

/* breadcrumb above the page */
.nav-crumb{{font-size:13px;color:#6B7385;margin:0 0 .5rem}}
.nav-crumb b{{color:inherit;font-weight:600}}
.nav-crumb .sep{{margin:0 6px;opacity:.6}}

@media (prefers-reduced-motion:reduce){{{_LINK}{{transition:none}}}}
</style>"""


def _page(render, key, label, icon):
    def view():
        render(key)

    return st.Page(view, title=label, icon=f":material/{icon}:",
                   url_path=key, default=key == "home")


def _breadcrumb(menu: str) -> str:
    for group, items in GROUPS.items():
        for key, label, _ in items:
            if key == menu:
                return (f'<div class="nav-crumb">{html.escape(group)}'
                        f'<span class="sep">/</span><b>{html.escape(label)}</b></div>')
    return ""


def run_navigation(render, sidebar_header, sidebar_status, badges=None):
    """Build the pages, draw the sidebar and run the selected page.

    badges: optional {menu_key: count}, e.g. {"signal_operations": 12}.
    A count > 0 is shown next to the label.
    """
    badges = badges or {}
    pages = {key: _page(render, key, label, icon)
             for items in GROUPS.values() for key, label, icon in items}
    current = st.navigation(list(pages.values()), position="hidden")
    menu = next(key for key, page in pages.items() if page is current)

    # Same session-state contract as before
    if st.session_state.get("current_menu") != menu:
        st.session_state.current_menu = menu
        st.session_state.current_operation = None

    st.html(get_accent_css(menu))
    st.html(_css(SIDEBAR_STYLE if SIDEBAR_STYLE in _THEMES else "light"))

    with st.sidebar:
        sidebar_header()
        for i, (group, items) in enumerate(GROUPS.items()):
            st.html(f'<div class="nav-group{" first" if i == 0 else ""}" '
                    f'style="--g:{_GROUP_COLORS.get(group, "#94A3B8")}">{html.escape(group)}</div>')
            for key, label, _ in items:
                count = badges.get(key, 0)
                text = f"{label}  ({count})" if count else label
                with st.container(key=f"nav_{key}__active" if key == menu else f"nav_{key}"):
                    st.page_link(pages[key], label=text)
        sidebar_status()

    if SHOW_BREADCRUMB:
        st.html(_breadcrumb(menu))
    current.run()