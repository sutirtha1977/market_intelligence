# core/widgets.py

"""
Reusable widget styling for the analytics app.

* ``get_*_tab_styles``  -> style dicts for streamlit-option-menu (accent aware)
* ``apply_widget_styles`` -> ONE <style> block for buttons, controls, cards,
                             and feedback (alerts + progress)

Usage (once per run, e.g. in setup_page):
    apply_widget_styles()                  # everything
    apply_widget_styles("radio", "inputs") # only some parts
"""

from functools import lru_cache

import streamlit as st

from core.styles import (
    Accent,
    CARD_SHADOW,
    COLOR_MAP,
    DEFAULT_ACCENT,
    FONT_FAMILY,
    FONT_SIZE,
    get_color,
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
    disabled_bg = get_color("gray-20", "#E2E8F0")
    disabled_text = get_color("gray-70", "#475569")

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
    a = _accent(accent)

    return {
        "container": {
            "padding": "5px",
            "background": COLOR_MAP["white"],
            "border": f"1px solid {COLOR_MAP['border-light']}",
            "border-radius": "14px",
            "box-shadow": CARD_SHADOW,
        },
        "nav": {"gap": "4px"},
        "nav-link": {
            "font-size": _px(font_size, -1),
            "font-family": FONT_FAMILY,
            "font-weight": "500",
            "letter-spacing": "0.2px",
            "text-align": "center",
            "color": COLOR_MAP["text-secondary"],
            "background": "transparent",
            "padding": "7px 14px",
            "border-radius": "10px",
            "transition": "all 0.2s ease",
            "--hover-color": a.soft,
        },
        "nav-link-selected": {
            "background": f"linear-gradient(135deg, {a.main}, {a.end})",
            "color": COLOR_MAP["white"],
            "font-weight": "600",
            "box-shadow": f"0 6px 14px {a.main}45",
        },
    }


def get_horizontal_internal_tab_styles(
    accent: Accent | tuple[str, str, str, str] | None = None,
) -> dict[str, dict[str, str]]:
    """Secondary (in-page) tabs: slim underline tabs with a tinted active state."""
    a = _accent(accent)

    return {
        "container": {
            "padding": "0",
            "background": "transparent",
            "border-bottom": f"1px solid {COLOR_MAP['border-light']}",
            "margin-bottom": "10px",
        },
        "nav": {"gap": "6px"},
        "nav-link": {
            "font-size": "13px",
            "font-family": FONT_FAMILY,
            "font-weight": "500",
            "padding": "6px 12px",
            "border-radius": "8px 8px 0 0",
            "color": COLOR_MAP["text-secondary"],
            "background": "transparent",
            "border-bottom": "2px solid transparent",
            "transition": "all 0.2s ease",
            "--hover-color": a.soft,
        },
        "nav-link-selected": {
            "color": a.dark,
            "font-weight": "600",
            "background": a.soft,
            "border-bottom": f"2px solid {a.main}",
        },
    }


def get_vertical_tab_styles(
    accent: Accent | tuple[str, str, str, str] | None = None,
) -> dict[str, dict[str, str]]:
    """Sidebar navigation: rounded rows, filled gradient on the active row."""
    a = _accent(accent)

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
            "color": COLOR_MAP["text-secondary"],
            "border-radius": "12px",
            "background": "transparent",
            "border-left": "3px solid transparent",
            "transition": "all 0.2s ease",
            "--hover-color": a.soft,
        },
        "nav-link-selected": {
            "background": f"linear-gradient(135deg, {a.main}, {a.end})",
            "color": COLOR_MAP["white"],
            "font-weight": "600",
            "border-left": f"3px solid {a.dark}",
            "box-shadow": f"0 6px 14px {a.main}40",
        },
    }


# ==========================================================
# CSS (colors come from --accent* variables set in app.py)
# ==========================================================

@lru_cache(maxsize=1)
def _css_parts() -> dict[str, str]:
    C = COLOR_MAP
    acc = "var(--accent, %s)" % DEFAULT_ACCENT.main
    acc_dark = "var(--accent-dark, %s)" % DEFAULT_ACCENT.dark
    acc_soft = "var(--accent-soft, %s)" % DEFAULT_ACCENT.soft

    # Shared helpers (all derived from the accent variables, so every section
    # of the app keeps its own colour).
    grad = f"linear-gradient(135deg, {acc_dark}, {acc})"
    ring = f"0 0 0 3px color-mix(in srgb, {acc} 22%, transparent)"
    glow = f"0 6px 14px color-mix(in srgb, {acc} 35%, transparent)"

    select = f"""
    div[data-baseweb="select"] > div {{
        min-height: 38px;
        border: 1px solid {C['border-light']} !important;
        border-radius: 10px !important;
        background: {C['white']} !important;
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
        color: {C['text-primary']} !important;
    }}
    div[data-baseweb="select"] svg {{ color: {acc} !important; }}
    ul[role="listbox"] {{
        padding: 6px;
        border: 1px solid {C['border-light']} !important;
        border-radius: 12px !important;
        background: {C['white']};
        box-shadow: 0 12px 28px rgba(15, 23, 42, .14);
    }}
    li[role="option"] {{
        padding: 8px 12px !important;
        margin: 1px 0;
        font-family: {FONT_FAMILY} !important;
        font-size: {FONT_SIZE};
        color: {C['text-secondary']};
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
        background: {C['gray-30']};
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
        border: 1px solid {C['border-light']};
        border-radius: 999px;
        background: {C['white']};
        cursor: pointer;
        transition: all .18s ease;
    }}
    [data-testid="stRadio"] label > div:first-child {{ display: none; }}  /* hide the dot */
    [data-testid="stRadio"] label p {{
        font-family: {FONT_FAMILY};
        font-size: 13px;
        font-weight: 500;
        color: {C['text-secondary']};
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
        color: {C['white']};
        font-weight: 600;
    }}
    """

    expander = f"""
    [data-testid="stExpander"] {{
        overflow: hidden;
        border: 1px solid {C['border-light']} !important;
        border-left: 4px solid {acc} !important;
        border-radius: 14px !important;
        background: {C['bg-card']} !important;
        box-shadow: {CARD_SHADOW};
        transition: box-shadow .2s ease;
    }}
    [data-testid="stExpander"]:hover {{
        box-shadow: 0 10px 24px rgba(15, 23, 42, .10);
    }}
    [data-testid="stExpander"] details summary {{
        padding: .7rem 1rem !important;
        background: linear-gradient(90deg, {acc_soft}, {C['white']}) !important;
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
        background: {C['bg-surface']} !important;
    }}
    """

    inputs = f"""
    [data-baseweb="input"], [data-baseweb="textarea"] {{
        border: 1px solid {C['border-light']} !important;
        border-radius: 10px !important;
        background: {C['gray-5']} !important;
        transition: border-color .2s ease, box-shadow .2s ease, background .2s ease;
    }}
    [data-baseweb="input"]:hover, [data-baseweb="textarea"]:hover {{
        border-color: {C['gray-50']} !important;
    }}
    [data-baseweb="input"]:focus-within, [data-baseweb="textarea"]:focus-within {{
        border-color: {acc} !important;
        background: {C['white']} !important;
        box-shadow: {ring};
    }}
    [data-baseweb="input"]:has(input:disabled) {{
        background: {C['gray-10']} !important;
        border-color: {C['border-light']} !important;
        opacity: .85;
    }}
    [data-baseweb="input"] input, [data-baseweb="textarea"] textarea {{
        font-family: {FONT_FAMILY};
        font-size: {FONT_SIZE};
        color: {C['text-primary']};
    }}
    [data-baseweb="input"] input::placeholder,
    [data-baseweb="textarea"] textarea::placeholder {{
        color: {C['text-muted']};
    }}
    [data-testid="stWidgetLabel"] p {{
        font-family: {FONT_FAMILY};
        font-size: 13px;
        font-weight: 600;
        letter-spacing: .2px;
        color: {C['text-secondary']};
    }}
    """

    cards = f"""
    [data-testid="stVerticalBlockBorderWrapper"] {{
        border: 1px solid {C['border-light']} !important;
        border-radius: 14px !important;
        background: {C['white']};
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
        color: {C['text-secondary']};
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