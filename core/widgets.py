# core/widgets.py

from functools import lru_cache

import streamlit as st
import re

from core.styles import (
    Accent,
    CARD_SHADOW,
    COLOR_MAP,
    DEFAULT_ACCENT,
    FONT_FAMILY,
    FONT_SIZE,
    FONT_WEIGHTS,
    SHADOWS,
)

__all__ = [
    "Accent",
    "get_horizontal_tab_styles",
    "get_horizontal_internal_tab_styles",
    "get_vertical_tab_styles",
    "apply_widget_styles",
    "style_action_button",
    "style_selectbox",
    "style_radio",
    "apply_expander_style",
    "style_inputs",
    "style_home",
]


# ==========================================================
# ACCENT
# ==========================================================

def _accent(accent: Accent | tuple[str, str, str, str] | None) -> Accent:
    """Accept an Accent, a plain four-value tuple, or None."""
    if accent is None:
        return DEFAULT_ACCENT
    return accent if isinstance(accent, Accent) else Accent(*accent)


def _px(value: str, offset: int = 0) -> str:
    """'13px' -> '11px' (offset=-2). Tolerates values like '13'."""
    return f"{int(str(value).lower().replace('px', '').strip()) + offset}px"


def _button_css(start: str | None = None, end: str | None = None) -> str:
    start = start or "var(--accent, #3B82F6)"
    end = end or "var(--accent-end, #1D4ED8)"
    disabled_bg = "var(--mi-surface-alt, #E2E8F0)"
    disabled_text = "var(--mi-text-secondary, #475569)"

    return f"""
    div.stButton > button, div.stDownloadButton > button {{
        background: linear-gradient(135deg, {start}, {end}) !important;
        border: none !important;
        border-radius: 10px !important;
        padding: 9px 18px !important;
        font-family: {FONT_FAMILY} !important;
        font-size: {FONT_SIZE} !important;
        font-weight: 600 !important;
        color: white !important;
        box-shadow: 0 2px 6px color-mix(in srgb, {start} 12%, transparent),
                    0 8px 18px color-mix(in srgb, {start} 20%, transparent);
        transition: transform 0.18s ease, box-shadow 0.18s ease, filter 0.18s ease;
    }}
    div.stButton > button:hover, div.stDownloadButton > button:hover {{
        transform: translateY(-1px);
        box-shadow: 0 4px 12px color-mix(in srgb, {start} 18%, transparent),
                    0 12px 24px color-mix(in srgb, {start} 28%, transparent);
        filter: brightness(1.05);
    }}
    div.stButton > button:active, div.stDownloadButton > button:active {{
        transform: translateY(0);
    }}
    div.stButton > button:focus-visible,
    div.stDownloadButton > button:focus-visible {{
        outline: 2px solid {start} !important;
        outline-offset: 3px;
    }}
    div.stButton > button:disabled, div.stDownloadButton > button:disabled {{
        background: {disabled_bg} !important;
        color: {disabled_text} !important;
        box-shadow: none !important;
        transform: none !important;
    }}
    @media (prefers-reduced-motion: reduce) {{
        div.stButton > button, div.stDownloadButton > button {{
            transition: none;
        }}
    }}
    """


def style_action_button(
    start: str | None = None,
    end: str | None = None,
) -> None:
    """Apply the shared action-button treatment, with optional custom colors."""
    st.html(f"<style>{_button_css(start, end)}</style>")


# ==========================================================
# OPTION-MENU STYLE DICTS
# ==========================================================
# Note: streamlit-option-menu has no "nav-link:hover" key. Hover colour is set
# with the documented "--hover-color" variable inside "nav-link".

def get_horizontal_tab_styles(
    font_size: str = FONT_SIZE,
    accent: Accent | tuple[str, str, str, str] | None = None,
) -> dict[str, dict[str, str]]:
    """Primary tab bar: floating white pill bar, vivid gradient on the active tab."""
    a = _accent(accent) if accent is not None else None
    active_start = a.main if a else (
        f"var(--accent, var(--mi-accent, {DEFAULT_ACCENT.main}))"
    )
    active_end = a.end if a else (
        f"var(--accent-end, var(--mi-accent, {DEFAULT_ACCENT.end}))"
    )

    return {
        "container": {
            "padding": "5px",
            "background": f"var(--mi-surface, {COLOR_MAP['white']})",
            "border": f"1px solid var(--mi-border, {COLOR_MAP['border-light']})",
            "border-radius": "14px",
            "box-shadow": CARD_SHADOW,
        },
        "nav": {"gap": "4px"},
        "nav-link": {
            "font-size": _px(font_size, -1),
            "font-family": FONT_FAMILY,
            "font-weight": FONT_WEIGHTS["medium"],
            "letter-spacing": "0.2px",
            "text-align": "center",
            "color": f"var(--mi-text-secondary, {COLOR_MAP['text-secondary']})",
            "background": "transparent",
            "padding": "7px 14px",
            "border-radius": "10px",
            "transition": "all 0.2s ease",
            "--hover-color": f"var(--mi-accent-soft, {COLOR_MAP['primary-light']})",
        },
        "nav-link-selected": {
            "background": f"linear-gradient(135deg, {active_start}, {active_end})",
            "color": COLOR_MAP["white"],
            "font-weight": FONT_WEIGHTS["semibold"],
            "box-shadow": SHADOWS["accent_tab"].format(accent=active_start),
        },
    }


def get_horizontal_internal_tab_styles(
    accent: Accent | tuple[str, str, str, str] | None = None,
) -> dict[str, dict[str, str]]:
    """Secondary (in-page) tabs: slim underline tabs with a tinted active state."""
    a = _accent(accent) if accent is not None else None
    active = a.main if a else (
        f"var(--accent, var(--mi-accent, {DEFAULT_ACCENT.main}))"
    )
    active_dark = a.dark if a else (
        f"var(--accent-dark, var(--mi-accent-dark, {DEFAULT_ACCENT.dark}))"
    )
    active_soft = a.soft if a else (
        f"var(--accent-soft, var(--mi-accent-soft, {DEFAULT_ACCENT.soft}))"
    )

    return {
        "container": {
            "padding": "0",
            "background": "transparent",
            "border-bottom": f"1px solid var(--mi-border, {COLOR_MAP['border-light']})",
            "margin-bottom": "10px",
        },
        "nav": {"gap": "6px"},
        "nav-link": {
            "font-size": _px(FONT_SIZE, -1),
            "font-family": FONT_FAMILY,
            "font-weight": FONT_WEIGHTS["medium"],
            "padding": "6px 12px",
            "border-radius": "8px 8px 0 0",
            "color": f"var(--mi-text-secondary, {COLOR_MAP['text-secondary']})",
            "background": "transparent",
            "border-bottom": "2px solid transparent",
            "transition": "all 0.2s ease",
            "--hover-color": active_soft,
        },
        "nav-link-selected": {
            "color": active_dark,
            "font-weight": FONT_WEIGHTS["semibold"],
            "background": active_soft,
            "border-bottom": f"2px solid {active}",
        },
    }


def get_vertical_tab_styles(
    accent: Accent | tuple[str, str, str, str] | None = None,
) -> dict[str, dict[str, str]]:
    """Sidebar navigation: rounded rows, filled gradient on the active row."""
    a = _accent(accent) if accent is not None else None
    active_start = a.main if a else "var(--accent, var(--mi-accent, #3454D1))"
    active_end = a.end if a else "var(--accent-end, var(--mi-accent, #3454D1))"
    active_dark = a.dark if a else "var(--accent-dark, var(--mi-accent-dark, #243B99))"
    active_soft = a.soft if a else "var(--accent-soft, var(--mi-accent-soft, #E8ECFB))"

    return {
        "container": {"padding": "6px", "background": "transparent"},
        "nav": {"gap": "4px"},
        "nav-link": {
            "font-size": "14px",
            "font-family": FONT_FAMILY,
            "font-weight": "500",
            "text-align": "left",
            "margin": "3px 0",
            "padding": "10px 14px",
            "color": "var(--mi-text-secondary, #4B5563)",
            "border-radius": "12px",
            "background": "transparent",
            "border-left": "3px solid transparent",
            "transition": "all 0.2s ease",
            "--hover-color": active_soft,
        },
        "nav-link-selected": {
            "background": f"linear-gradient(135deg, {active_start}, {active_end})",
            "color": "#FFFFFF",
            "font-weight": "600",
            "border-left": f"3px solid {active_dark}",
            "box-shadow": f"0 6px 14px color-mix(in srgb, {active_start} 25%, transparent)",
        },
    }


# ==========================================================
# CSS (colors come from --accent* variables set in app.py)
# ==========================================================

@lru_cache(maxsize=1)
def _css_parts() -> dict[str, str]:
    acc = "var(--accent, %s)" % DEFAULT_ACCENT.main
    acc_dark = "var(--accent-dark, %s)" % DEFAULT_ACCENT.dark
    acc_soft = "var(--accent-soft, %s)" % DEFAULT_ACCENT.soft
    surface = "var(--mi-surface, #FFFFFF)"
    surface_alt = "var(--mi-surface-alt, #F9FAFB)"
    border = "var(--mi-border, #E4E7EC)"
    text = "var(--mi-text, #111827)"
    text_secondary = "var(--mi-text-secondary, #4B5563)"
    text_muted = "var(--mi-text-muted, #6B7280)"

    # Shared helpers (all derived from the accent variables, so every section
    # of the app keeps its own colour).
    grad = f"linear-gradient(135deg, {acc_dark}, {acc})"
    ring = f"0 0 0 3px color-mix(in srgb, {acc} 22%, transparent)"
    glow = f"0 6px 14px color-mix(in srgb, {acc} 35%, transparent)"

    select = f"""
    div[data-baseweb="select"] > div {{
        min-height: 38px;
        border: 1px solid {border} !important;
        border-radius: 10px !important;
        background: {surface} !important;
        transition: border-color .18s ease, box-shadow .18s ease;
    }}
    div[data-baseweb="select"] > div:hover {{
        border-color: {acc} !important;
    }}
    div[data-baseweb="select"] > div:focus-within {{
        border-color: {acc} !important;
        box-shadow: {ring};
    }}
    div[data-baseweb="select"] span {{
        font-family: {FONT_FAMILY} !important;
        font-size: {FONT_SIZE} !important;
        font-weight: 500;
        color: {text} !important;
    }}
    div[data-baseweb="select"] svg {{ color: {acc} !important; }}
    ul[role="listbox"] {{
        padding: 6px;
        border: 1px solid {border} !important;
        border-radius: 12px !important;
        background: {surface};
        box-shadow: 0 12px 28px rgba(15, 23, 42, .14);
    }}
    li[role="option"] {{
        padding: 8px 12px !important;
        margin: 1px 0;
        font-family: {FONT_FAMILY} !important;
        font-size: {FONT_SIZE};
        color: {text_secondary};
        border-radius: 8px;
        transition: background .15s ease, color .15s ease;
    }}
    li[role="option"]:hover {{
        background: {acc_soft} !important;
        color: {acc_dark} !important;
    }}
    li[aria-selected="true"] {{
        background: {acc_soft} !important;
        color: {acc_dark} !important;
        font-weight: 600;
        box-shadow: inset 3px 0 0 {acc};
    }}
    ul[role="listbox"]::-webkit-scrollbar {{ width: 6px; }}
    ul[role="listbox"]::-webkit-scrollbar-thumb {{
        background: {border};
        border-radius: 10px;
    }}
    """

    radio = f"""
    [data-testid="stRadio"] div[role="radiogroup"] {{
        display: inline-flex;
        flex-wrap: wrap;
        gap: 6px;
    }}
    [data-testid="stRadio"] label {{
        padding: 5px 14px;
        border: 1px solid {border};
        border-radius: 999px;
        background: {surface};
        cursor: pointer;
        transition: all .18s ease;
    }}
    [data-testid="stRadio"] label > div:first-child {{ display: none; }}  /* hide the dot */
    [data-testid="stRadio"] label p {{
        font-family: {FONT_FAMILY};
        font-size: 13px;
        font-weight: 500;
        color: {text_secondary};
    }}
    [data-testid="stRadio"] label:hover {{
        border-color: {acc};
        background: {acc_soft};
    }}
    [data-testid="stRadio"] label:has(input:checked) {{
        border-color: transparent;
        background: {grad};
        box-shadow: {glow};
    }}
    [data-testid="stRadio"] label:has(input:checked) p {{
        color: #FFFFFF;
        font-weight: 600;
    }}
    """

    expander = f"""
    [data-testid="stExpander"] {{
        overflow: hidden;
        border: 1px solid {border} !important;
        border-left: 4px solid {acc} !important;
        border-radius: 14px !important;
        background: {surface} !important;
        box-shadow: {CARD_SHADOW};
        transition: box-shadow .2s ease;
    }}
    [data-testid="stExpander"]:hover {{
        box-shadow: 0 10px 24px rgba(15, 23, 42, .10);
    }}
    [data-testid="stExpander"] details summary {{
        padding: .7rem 1rem !important;
        background: linear-gradient(90deg, {acc_soft}, {surface}) !important;
        transition: filter .15s ease;
    }}
    [data-testid="stExpander"] details summary:hover {{ filter: brightness(.98); }}
    [data-testid="stExpander"] details summary p {{
        font-weight: 600;
        color: {acc_dark};
    }}
    [data-testid="stExpander"] details summary svg {{ color: {acc} !important; }}
    [data-testid="stExpander"] details > div {{
        padding: 1rem 1.25rem !important;
        background: {surface_alt} !important;
    }}
    """

    inputs = f"""
    [data-baseweb="input"], [data-baseweb="textarea"] {{
        border: 1px solid {border} !important;
        border-radius: 10px !important;
        background: {surface_alt} !important;
        transition: border-color .2s ease, box-shadow .2s ease, background .2s ease;
    }}
    [data-baseweb="input"]:hover, [data-baseweb="textarea"]:hover {{
        border-color: {text_muted} !important;
    }}
    [data-baseweb="input"]:focus-within, [data-baseweb="textarea"]:focus-within {{
        border-color: {acc} !important;
        background: {surface} !important;
        box-shadow: {ring};
    }}
    [data-baseweb="input"]:has(input:disabled) {{
        background: {surface_alt} !important;
        border-color: {border} !important;
        opacity: .85;
    }}
    [data-baseweb="input"] input, [data-baseweb="textarea"] textarea {{
        font-family: {FONT_FAMILY};
        font-size: {FONT_SIZE};
        color: {text};
    }}
    [data-baseweb="input"] input::placeholder,
    [data-baseweb="textarea"] textarea::placeholder {{
        color: {text_muted};
    }}
    [data-testid="stWidgetLabel"] p {{
        font-family: {FONT_FAMILY};
        font-size: 13px;
        font-weight: 600;
        letter-spacing: .2px;
        color: {text_secondary};
    }}
    """

    cards = f"""
    [data-testid="stVerticalBlockBorderWrapper"] {{
        border: 1px solid {border} !important;
        border-radius: 14px !important;
        background: {surface};
        box-shadow: {CARD_SHADOW};
    }}
    """

    feedback = f"""
    [data-testid="stAlert"] {{
        border-radius: 12px;
        font-family: {FONT_FAMILY};
        font-size: {FONT_SIZE};
    }}
    [data-testid="stProgress"] [role="progressbar"] {{
        border-radius: 999px;
    }}
    [data-testid="stProgress"] [role="progressbar"] > div {{
        background: {grad} !important;
        border-radius: 999px;
    }}
    [data-testid="stProgress"] p {{
        font-family: {FONT_FAMILY};
        font-size: 13px;
        color: {text_secondary};
    }}
    """

    buttons = _button_css()

    return {
        "buttons": buttons,
        "select": select,
        "radio": radio,
        "expander": expander,
        "inputs": inputs,
        "cards": cards,
        "feedback": feedback,
    }


# ==========================================================
# PUBLIC API
# ==========================================================

def apply_widget_styles(*parts: str) -> None:
    """Inject one <style> block. No arguments = all parts."""
    css = _css_parts()
    names = parts or tuple(css)

    unknown = [n for n in names if n not in css]
    if unknown:
        raise ValueError(f"Unknown style part(s): {unknown}. Choose from {list(css)}")

    st.html("<style>" + "".join(css[n] for n in names) + "</style>")


# Backward-compatible wrappers (same names as before)
def style_selectbox() -> None:
    apply_widget_styles("select")


def style_radio() -> None:
    apply_widget_styles("radio")


def apply_expander_style() -> None:
    apply_widget_styles("expander")


def style_inputs() -> None:
    apply_widget_styles("inputs")
    
# Tokens: {{key}} -> COLOR_MAP[key]; {{font}}, {{shadow}}, {{shadow-hover}} are extras.
_HOME_CSS = """
/* ------------------------------------------------------------------
   MOTION
------------------------------------------------------------------ */
@keyframes hm-rise  {from {opacity:0; transform:translateY(12px);} to {opacity:1; transform:none;}}
@keyframes hm-flow  {0% {background-position:0% 50%;} 50% {background-position:100% 50%;} 100% {background-position:0% 50%;}}
@keyframes hm-float {0%,100% {transform:translateY(0);} 50% {transform:translateY(-8px);}}
@keyframes hm-pulse {0% {box-shadow:0 0 0 0 rgba(74,222,128,.65);} 70% {box-shadow:0 0 0 9px rgba(74,222,128,0);} 100% {box-shadow:0 0 0 0 rgba(74,222,128,0);}}

@media (prefers-reduced-motion: reduce) {
    .hm-hero, .hm-hero::before, .hm-hero::after, .kpi, .card, .hm-dot, .hm-live::before {animation:none !important;}
}

/* ------------------------------------------------------------------
   BASE CARD (also used by the SRT heatmap section)
------------------------------------------------------------------ */
.card, .card * {font-family:{{font}}; font-variant-numeric:tabular-nums;}
.card {
    position:relative; overflow:hidden;
    background:linear-gradient(180deg,var(--mi-surface,#FFFFFF) 0%,{{bg-surface}} 100%);
    border:1px solid {{card-border}}; border-radius:16px;
    padding:16px 20px; color:{{text-primary}}; font-size:13.5px; line-height:1.4;
    box-shadow:{{shadow}};
    animation:hm-rise .55s ease both;
}
.card::before {
    content:""; position:absolute; inset:0 0 auto 0; height:3px;
    background:linear-gradient(90deg,var(--accent,{{blue-60}}),var(--accent-end,{{teal-50}}));
}

/* ------------------------------------------------------------------
   HERO BANNER
------------------------------------------------------------------ */
.hm-hero, .hm-hero * {font-family:{{font}};}
.hm-hero {
    position:relative; overflow:hidden;
    display:flex; justify-content:space-between; align-items:center; gap:24px; flex-wrap:wrap;
    padding:26px 30px; border-radius:20px; color:#fff;
    background:linear-gradient(120deg,var(--accent-dark,{{blue-80}}) 0%,var(--accent,{{blue-60}}) 55%,var(--accent-end,{{teal-50}}) 100%);
    background-size:220% 220%;
    box-shadow:0 22px 44px -22px var(--accent-shadow,rgba(37,99,235,.5));
    animation:hm-flow 18s ease infinite, hm-rise .5s ease both;
}
.hm-hero::before, .hm-hero::after {
    content:""; position:absolute; border-radius:50%; pointer-events:none;
    background:radial-gradient(circle,rgba(255,255,255,.26),rgba(255,255,255,0) 70%);
}
.hm-hero::before {width:300px; height:300px; right:-70px; top:-150px; animation:hm-float 10s ease-in-out infinite;}
.hm-hero::after  {width:220px; height:220px; left:32%; bottom:-140px; animation:hm-float 13s ease-in-out infinite reverse;}
.hm-hero > * {position:relative; z-index:1;}

.hm-eyebrow {font-size:11.5px; font-weight:700; letter-spacing:.12em; text-transform:uppercase; opacity:.78;}
.hm-title   {font-size:28px; font-weight:800; letter-spacing:-.02em; line-height:1.2; margin-top:4px;}
.hm-sub     {font-size:14px; opacity:.85; margin-top:4px;}
.hm-hero-right {display:flex; flex-direction:column; align-items:flex-end; gap:10px;}
.hm-clock   {font-size:30px; font-weight:800; letter-spacing:-.02em; line-height:1; font-variant-numeric:tabular-nums;}
.hm-clock small {font-size:12px; font-weight:700; letter-spacing:.1em; opacity:.75; margin-left:6px;}

.hm-status {
    display:inline-flex; align-items:center; gap:9px; padding:6px 14px; border-radius:999px;
    font-size:12.5px; font-weight:700; letter-spacing:.03em;
    background:rgba(255,255,255,.16); border:1px solid rgba(255,255,255,.3);
    backdrop-filter:blur(6px);
}
.hm-dot {width:9px; height:9px; border-radius:50%; background:#fff;}
.hm-status.open   .hm-dot {background:#4ADE80; animation:hm-pulse 1.8s infinite;}
.hm-status.pre    .hm-dot {background:#FDE047;}
.hm-status.closed .hm-dot {background:#FCA5A5;}

@media (max-width:700px) {
    .hm-hero-right {align-items:flex-start;}
    .hm-title {font-size:23px;}
}


/* ------------------------------------------------------------------
   KPI CARDS
------------------------------------------------------------------ */
.kpi-grid {display:grid; grid-template-columns:repeat(auto-fit,minmax(220px,1fr)); gap:14px;}
.kpi, .kpi * {font-family:{{font}}; font-variant-numeric:tabular-nums;}
.kpi {
    --k:var(--accent,{{blue-60}});
    position:relative; overflow:hidden;
    padding:16px 18px 15px 22px; border-radius:16px;
    border:1px solid {{card-border}};
    background:linear-gradient(135deg,color-mix(in srgb,var(--k) 9%,var(--mi-surface,#FFFFFF)) 0%,var(--mi-surface,#FFFFFF) 62%);
    box-shadow:{{shadow}};
    animation:hm-rise .55s ease both;
    transition:transform .2s ease, box-shadow .2s ease;
}
.kpi::before {content:""; position:absolute; left:0; top:0; bottom:0; width:4px; background:var(--k);}
.kpi:hover   {transform:translateY(-3px); box-shadow:{{shadow-hover}};}
.kpi.up      {--k:{{bullish}};}
.kpi.down    {--k:{{bearish}};}
.kpi:nth-child(2) {animation-delay:.07s;}
.kpi:nth-child(3) {animation-delay:.14s;}
.kpi:nth-child(4) {animation-delay:.21s;}

.kpi-top {display:flex; align-items:center; justify-content:space-between; gap:10px; margin-bottom:10px;}
.kpi-lbl {font-size:11.5px; font-weight:700; letter-spacing:.08em; text-transform:uppercase; color:{{text-secondary}};}
.kpi-val {font-size:28px; font-weight:800; letter-spacing:-.02em; line-height:1.1; color:{{text-primary}};}
.kpi-val.sm {font-size:18px; line-height:1.3;}
.kpi-foot {display:flex; flex-wrap:wrap; align-items:center; gap:6px; margin-top:10px; min-height:22px;}
.kpi-wm {
    position:absolute; right:-4px; bottom:-14px; font-size:78px; line-height:1;
    color:var(--k); opacity:.07; pointer-events:none;
    transition:transform .3s ease, opacity .3s ease;
}
.kpi:hover .kpi-wm {transform:scale(1.12) rotate(-6deg); opacity:.13;}

/* icon badges */
.ico {display:grid; place-items:center; flex:0 0 36px; width:36px; height:36px; border-radius:11px;
      font-size:16px; color:#fff; box-shadow:0 8px 14px -8px rgba(15,23,42,.55);}
.ico i {line-height:1; color:#fff;}
.ico.amber  {background:linear-gradient(135deg,{{orange-70}},{{yellow-50}});}
.ico.violet {background:linear-gradient(135deg,{{violet-70}},{{blue-60}});}
.ico.cyan   {background:linear-gradient(135deg,{{blue-60}},#06B6D4);}
.ico.gold   {background:linear-gradient(135deg,#F59E0B,#FACC15);}
.ico.green  {background:linear-gradient(135deg,{{green-70}},{{teal-50}});}
.ico.rose   {background:linear-gradient(135deg,{{rose-600}},{{orange-50}});}
.ico.blue   {background:linear-gradient(135deg,{{blue-70}},{{blue-50}});}
.ico.teal   {background:linear-gradient(135deg,{{teal-70}},{{teal-50}});}

/* pills */
.tag  {font-size:11.5px; font-weight:700; letter-spacing:.03em; color:{{violet-70}};
       background:{{ai-accent-bg}}; border:1px solid {{violet-30}}; border-radius:999px; padding:1px 9px;}
.when {font-size:12px; font-weight:700; color:{{orange-70}};
       background:{{orange-30}}55; border:1px solid {{orange-30}}; border-radius:999px; padding:1px 10px;}
.pmuted {font-size:12px; font-weight:600; color:{{text-secondary}};
         background:{{gray-10}}; border:1px solid {{border-light}}; border-radius:999px; padding:1px 10px;}
.chg  {font-size:12px; font-weight:700; border-radius:999px; padding:1px 9px;}
.chg.neg {color:{{bearish}}; background:{{bearish-bg}};}
.chg.pos {color:{{bullish}}; background:{{bullish-bg}};}
.neg {color:{{bearish}};} .pos {color:{{bullish}};}
.muted {color:{{text-secondary}}; font-weight:500;}

/* ------------------------------------------------------------------
   CHIPS (shared)
------------------------------------------------------------------ */
.chips {display:flex; gap:6px; flex-wrap:wrap;}
.chip {display:inline-flex; align-items:baseline; gap:6px; font-size:12px;
       border:1px solid {{border-light}}; border-radius:999px; padding:2px 10px; background:{{bg-surface}};}
.chip .k {color:{{text-secondary}}; font-weight:500;}
.chip .n {font-weight:800;}
.chip.up   {border-color:{{green-40}}; background:{{bullish-bg}};}  .chip.up .n {color:{{bullish}};}
.chip.down {border-color:{{red-30}};   background:{{bearish-bg}};}  .chip.down .n {color:{{bearish}};}
.chip.flat .n {color:{{text-primary}};}

/* ------------------------------------------------------------------
   PANEL HEADER (news and other cards)
------------------------------------------------------------------ */
.hm-head {display:flex; justify-content:space-between; align-items:center; gap:8px; flex-wrap:wrap;
          border-bottom:1px solid {{border-light}}; padding-bottom:12px; margin:2px 0 4px;}
.hm-head h2 {display:flex; align-items:center; gap:10px; margin:0; padding:0;
             color:{{text-primary}}; font-size:16px; font-weight:800; white-space:nowrap;}
.hm-head h2 i {display:grid; place-items:center; width:28px; height:28px; border-radius:9px; font-size:14px; color:#fff;
               background:linear-gradient(135deg,var(--accent,{{blue-60}}),var(--accent-end,{{teal-50}}));
               box-shadow:0 6px 12px -6px var(--accent-shadow,rgba(37,99,235,.5));}
.hm-head-meta {display:flex; align-items:center; gap:8px; font-size:11.5px; font-weight:600; color:{{text-secondary}};}
.hm-live {display:inline-flex; align-items:center; gap:6px; font-size:10.5px; font-weight:800; letter-spacing:.1em;
          color:{{bullish}}; background:{{bullish-bg}}; border-radius:999px; padding:2px 9px;}
.hm-live::before {content:""; width:6px; height:6px; border-radius:50%; background:{{bullish}}; animation:hm-pulse 1.8s infinite;}

/* ------------------------------------------------------------------
   INDEX SRT HEATMAP (unchanged class names)
------------------------------------------------------------------ */
.srt-head {display:flex; justify-content:space-between; align-items:center; gap:12px; flex-wrap:wrap;
           border-bottom:1px solid {{border-light}}; padding-bottom:10px; margin:2px 0 10px;}
.srt-title {font-size:16px; font-weight:800; color:{{text-primary}}; letter-spacing:-.005em;}
.srt-title .sub {font-size:12px; font-weight:600; color:var(--accent-dark,{{blue-80}});
                 background:var(--accent-soft,{{blue-100}}); border-radius:999px; padding:2px 10px; margin-left:10px;}
.srt-rank {display:flex; align-items:center; gap:10px; flex-wrap:wrap; margin-bottom:6px;}
.srt-rank .rl {font-size:11.5px; font-weight:700; letter-spacing:.07em; text-transform:uppercase;
               min-width:66px; color:{{text-secondary}};}
.srt-rank.lead .rl {color:{{bullish}};}
.srt-rank.lag  .rl {color:{{bearish}};}
.srt-groups {display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:16px 24px; margin-top:14px;}
.srt-group.wide {grid-column:1 / -1;}
.srt-gt {display:flex; align-items:center; gap:8px; font-size:12px; font-weight:700; color:{{text-primary}};
         text-transform:uppercase; letter-spacing:.07em; margin-bottom:7px;}
.srt-gt::before {content:""; width:8px; height:8px; border-radius:50%;
         background:linear-gradient(135deg,var(--accent,{{blue-60}}),var(--accent-end,{{teal-50}}));
         box-shadow:0 0 0 3px var(--accent-soft,{{blue-100}});}
.srt-gt .cnt {font-weight:700; font-size:11px; color:{{text-secondary}}; background:{{gray-10}};
         border-radius:999px; padding:0 7px;}
.srt-grid {display:grid; grid-template-columns:repeat(auto-fill,minmax(132px,1fr)); gap:6px;}
.srt-tile {display:flex; justify-content:space-between; align-items:baseline; gap:6px;
           padding:6px 9px; border-radius:8px; border:1px solid {{border-light}}; border-left:3px solid {{gray-30}};
           font-size:12px; line-height:1.25; background:var(--mi-surface,#FFFFFF);
           transition:transform 140ms ease, box-shadow 140ms ease;}
.srt-tile:hover {transform:translateY(-2px); box-shadow:0 8px 14px -8px rgba(15,23,42,.5);}
.srt-tile.up   {border-left-color:{{bullish}}; background:linear-gradient(90deg,{{bullish-bg}}99,var(--mi-surface,#FFFFFF) 70%);}
.srt-tile.down {border-left-color:{{bearish}}; background:linear-gradient(90deg,{{bearish-bg}}99,var(--mi-surface,#FFFFFF) 70%);}
.srt-tile .n {overflow:hidden; text-overflow:ellipsis; white-space:nowrap; color:{{text-primary}}; font-weight:500;}
.srt-tile .v {font-weight:800; color:{{text-primary}};}
.srt-tile.up .v   {color:{{green-90}};}
.srt-tile.down .v {color:{{red-90}};}
.srt-tile.stale {opacity:.45; border-style:dashed;}
.srt-note {margin-top:14px; padding-top:10px; border-top:1px dashed {{border-light}};
           font-size:11.5px; color:{{text-muted}};}
@media (max-width:900px) {.srt-groups {grid-template-columns:1fr;}}

/* ------------------------------------------------------------------
   NEWS
------------------------------------------------------------------ */
.news-scroll {max-height:420px; overflow-y:auto; padding-right:6px;}
.news-scroll::-webkit-scrollbar {width:6px;}
.news-scroll::-webkit-scrollbar-thumb {background:{{gray-30}}; border-radius:6px;}
.news-day {position:sticky; top:0; z-index:1; background:var(--mi-surface,#FFFFFF); padding:10px 4px 6px;
           font-size:11.5px; font-weight:800; letter-spacing:.08em; text-transform:uppercase;
           color:var(--accent-dark,{{blue-80}}); border-bottom:2px solid var(--accent-soft,{{blue-100}});}
.news-row {display:grid; grid-template-columns:52px 1fr; gap:10px; padding:9px 6px; margin:0 -6px;
           border-bottom:1px solid {{table-border}}; border-radius:8px; font-size:13.5px; line-height:1.4;
           transition:background .15s ease, transform .15s ease;}
.news-row:last-child {border-bottom:none;}
.news-row:hover {background:var(--accent-soft,{{hover-bg}}); transform:translateX(2px);}
.news-row .tm {align-self:start; text-align:center; font-size:11.5px; font-weight:700;
               color:var(--accent-dark,{{blue-80}}); background:var(--accent-soft,{{blue-100}});
               border-radius:6px; padding:2px 0;}
.news-row a {color:{{text-primary}}; text-decoration:none; font-weight:500;}
.news-row a:hover {color:var(--accent,{{blue-70}}); text-decoration:underline;}
.news-empty {padding:14px 4px; color:{{text-secondary}}; font-size:13px;}
"""


def _build_home_css() -> str:
    extra = {
        "font": FONT_FAMILY,
        "shadow": CARD_SHADOW,
        "shadow-hover": "0 14px 30px -14px color-mix(in srgb, var(--accent, #2563EB) 45%, transparent)",
    }
    theme_colors = {
        "gray-0": "var(--mi-surface, #FFFFFF)",
        "gray-5": "var(--mi-surface-alt, #F9FAFB)",
        "gray-10": "var(--mi-surface-alt, #F9FAFB)",
        "gray-20": "var(--mi-border, #E4E7EC)",
        "gray-30": "var(--mi-border, #E4E7EC)",
        "gray-50": "var(--mi-text-muted, #6B7280)",
        "gray-70": "var(--mi-text-secondary, #4B5563)",
        "bg-surface": "var(--mi-surface-alt, #F9FAFB)",
        "card-border": "var(--mi-border, #E4E7EC)",
        "text-primary": "var(--mi-text, #111827)",
        "text-secondary": "var(--mi-text-secondary, #4B5563)",
        "text-muted": "var(--mi-text-muted, #6B7280)",
        "border-light": "var(--mi-border, #E4E7EC)",
        "table-border": "var(--mi-border, #E4E7EC)",
        "bullish": "var(--mi-up, #087F5B)",
        "bullish-bg": "var(--mi-up-bg, #E6F4EF)",
        "bearish": "var(--mi-down, #C92A2A)",
        "bearish-bg": "var(--mi-down-bg, #FBEAEA)",
        "green-40": "var(--mi-up-bg, #E6F4EF)",
        "green-90": "var(--mi-up, #087F5B)",
        "red-30": "var(--mi-down-bg, #FBEAEA)",
        "red-90": "var(--mi-down, #C92A2A)",
        "violet-70": "var(--mi-accent, #3454D1)",
        "violet-30": "var(--mi-border, #E4E7EC)",
        "ai-accent-bg": "var(--mi-accent-soft, #E8ECFB)",
        "blue-60": "var(--mi-accent, #3454D1)",
        "blue-70": "var(--mi-accent, #3454D1)",
        "blue-80": "var(--mi-accent-dark, #243B99)",
        "blue-100": "var(--mi-accent-soft, #E8ECFB)",
        "blue-50": "var(--mi-accent, #3454D1)",
        "teal-50": "var(--mi-accent, #3454D1)",
    }

    def sub(match):
        key = match.group(1)
        if key in extra:
            return extra[key]
        if key in theme_colors:
            return theme_colors[key]
        return COLOR_MAP[key]

    return re.sub(r"\{\{([\w-]+)\}\}", sub, _HOME_CSS)


@lru_cache(maxsize=1)
def _home_css() -> str:
    return _build_home_css()


def style_home() -> None:
    """Inject the home-page styles (hero, KPI cards, panels, SRT heatmap, news)."""
    st.html(f"<style>{_home_css()}</style>")
