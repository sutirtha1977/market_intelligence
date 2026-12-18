# core/navigation.py - grouped sidebar navigation on Streamlit's own router.
import streamlit as st

from core.styles import get_accent_css

# (menu key, label, Material icon). Keys match render_content_box() in app.py.
GROUPS = {
    "MARKETS": [
        ("home", "Market Overview", "dashboard"),
        ("symbol_operations", "Equity Overview", "candlestick_chart"),
        ("nse_index_overview", "NSE Indices", "monitoring"),
    ],
    "RESEARCH": [
        ("signal_operations", "Scanner Signals", "notifications"),
        ("scanner_operations", "Scanners", "radar"),
        ("strategy_operations", "Strategy Engine", "science"),
    ],
    "SYSTEM": [("admin_operations", "System Admin", "settings")],
}


_CSS = """<style>
section[data-testid="stSidebar"]{background:#0E1525!important;border-right:1px solid #1D2740!important}
section[data-testid="stSidebar"] [data-testid="stVerticalBlock"]{gap:.2rem}
section[data-testid="stSidebar"] [data-testid="stCaptionContainer"] p{color:#6F7C98!important;font-size:11px!important;
  font-weight:600;letter-spacing:.12em;margin:14px 0 2px;padding-left:12px}
section[data-testid="stSidebar"] a[data-testid="stPageLink-NavLink"]{padding:9px 12px;border-radius:8px;gap:12px;
  background:transparent;transition:background .15s}
section[data-testid="stSidebar"] a[data-testid="stPageLink-NavLink"] *{color:#AEB9D0!important;font-size:14px;font-weight:500}
section[data-testid="stSidebar"] a[data-testid="stPageLink-NavLink"]:hover{background:#18223A}
section[data-testid="stSidebar"] a:hover *{color:#FFFFFF!important}
section[data-testid="stSidebar"] [class*="st-key-nav_"][class*="_on"] a{background:#1F2C4D!important;box-shadow:inset 3px 0 0 #7C93F5}
section[data-testid="stSidebar"] [class*="st-key-nav_"][class*="_on"] a *{color:#FFFFFF!important;font-weight:600}
section[data-testid="stSidebar"] .sidebar-card{background:transparent!important;border:0!important;box-shadow:none!important;
  border-bottom:1px solid #1D2740!important;border-radius:0!important;padding:4px 4px 16px;margin:0}
section[data-testid="stSidebar"] .sidebar-card::after{display:none}
section[data-testid="stSidebar"] .sidebar-title{color:#FFFFFF!important}
section[data-testid="stSidebar"] .sidebar-tagline{color:#7F8CA8!important}
section[data-testid="stSidebar"] .sidebar-status{background:#141D31!important;border-color:#1D2740!important;
  box-shadow:none!important;color:#AEB9D0;margin-top:24px}
section[data-testid="stSidebar"] .sidebar-status b{color:#FFFFFF}
section[data-testid="stSidebar"] button{color:#AEB9D0!important}
</style>"""


SIDEBAR_STYLE = "light"   # "light" or "dark"

# icon color per section (light style)
_COLORS = {"home": "#4F46E5", "symbol_operations": "#0284C7", "nse_index_overview": "#0D9488",
           "signal_operations": "#DB2777", "scanner_operations": "#16A34A",
           "strategy_operations": "#7C3AED", "admin_operations": "#EA580C"}

_S = 'section[data-testid="stSidebar"]'
_LIGHT = f"""<style>
{_S}{{background:linear-gradient(180deg,#FFFFFF 0%,#F4F3FF 55%,#ECFEFF 100%)!important;border-right:1px solid #E6E8F5!important}}
{_S} a[data-testid="stPageLink-NavLink"] *{{color:#334155!important}}
{_S} a[data-testid="stPageLink-NavLink"]:hover{{background:#FFFFFF;box-shadow:0 4px 12px rgba(79,70,229,.12)}}
{_S} a:hover *{{color:#111827!important}}
{_S} [data-testid="stCaptionContainer"] p{{color:#8189A3!important}}
{_S} [data-testid="stIconMaterial"]{{padding:5px;border-radius:8px;font-size:18px!important}}
{_S} [class*="st-key-nav_"][class*="_on"] a{{background:linear-gradient(100deg,#4F46E5,#7C3AED 55%,#0EA5E9)!important;
  box-shadow:0 8px 18px rgba(79,70,229,.32)}}
{_S} [class*="st-key-nav_"][class*="_on"] a *{{color:#FFFFFF!important}}
{_S} .sidebar-title{{color:#111827!important}}
{_S} .sidebar-tagline{{color:#6B7280!important}}
{_S} .sidebar-card{{border-bottom-color:#E6E8F5!important}}
{_S} .sidebar-status{{background:#FFFFFF!important;border-color:#E6E8F5!important;color:#475569;
  box-shadow:0 4px 14px rgba(79,70,229,.10)!important}}
{_S} .sidebar-status b{{color:#111827}}
{_S} button{{color:#475569!important}}
""" + "".join(
    f'{_S} [class*="st-key-nav_{k}"] [data-testid="stIconMaterial"]{{color:{c}!important;background:{c}1A}}'
    f'{_S} .st-key-nav_{k}_on [data-testid="stIconMaterial"]{{color:#FFFFFF!important;background:rgba(255,255,255,.22)}}'
    for k, c in _COLORS.items()
) + "</style>"


def _page(render, key, label, icon):
    def view():
        render(key)

    return st.Page(view, title=label, icon=f":material/{icon}:",
                   url_path=key, default=key == "home")


def run_navigation(render, sidebar_header, sidebar_status):
    pages = {key: _page(render, key, label, icon)
             for items in GROUPS.values() for key, label, icon in items}
    current = st.navigation(list(pages.values()), position="hidden")
    menu = next(key for key, page in pages.items() if page is current)

    # Same session-state contract as before
    if st.session_state.get("current_menu") != menu:
        st.session_state.current_menu = menu
        st.session_state.current_operation = None

    st.html(get_accent_css(menu))
    st.html(_CSS)
    if SIDEBAR_STYLE == "light":
        st.html(_LIGHT)

    with st.sidebar:
        sidebar_header()
        for group, items in GROUPS.items():
            st.caption(group)
            for key, _, _ in items:
                with st.container(key=f"nav_{key}_on" if key == menu else f"nav_{key}"):
                    st.page_link(pages[key])
        sidebar_status()

    current.run()