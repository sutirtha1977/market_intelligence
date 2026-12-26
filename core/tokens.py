"""Design tokens: the only place colours are defined.

`css_variables()` publishes the active palette as `--mi-*` custom properties
for `core/theme.css`; charts read the same values from `active_palette()`.
Native widgets take their colours from `.streamlit/config.toml`, which mirrors
these values.
"""

import streamlit as st

FONT = "'IBM Plex Sans', -apple-system, BlinkMacSystemFont, 'Segoe UI', Arial, sans-serif"

LIGHT = {
    "bg": "#F5F7FB",
    "surface": "#FFFFFF",
    "surface-alt": "#F1F4F9",
    "border": "#DFE4EE",
    "text": "#14213D",
    "text-2": "#4A5878",
    "muted": "#5D6A88",
    "nav-text": "#141A23",
    "nav-muted": "#55606E",
    "nav-active": "#0B5CAD",
    "nav-active-bg": "#E8F1FC",
    "accent": "#3454D1",
    "accent-soft": "#E8ECFB",
    "up": "#087F5B",
    "up-soft": "#E1F3EC",
    "down": "#C92A2A",
    "down-soft": "#FBE9E9",
    "warn": "#9A5B00",
    "warn-soft": "#FFF1D6",
}

DARK = {
    "bg": "#0B0F17",
    "surface": "#121826",
    "surface-alt": "#1A2234",
    "border": "#29344B",
    "text": "#E8ECF5",
    "text-2": "#B4BED2",
    "muted": "#8D99B2",
    "nav-text": "#E8ECF5",
    "nav-muted": "#B4BED2",
    "nav-active": "#8EA2FF",
    "nav-active-bg": "#1E2847",
    "accent": "#8EA2FF",
    "accent-soft": "#1E2847",
    "up": "#3DD68C",
    "up-soft": "#11301F",
    "down": "#FF7B7B",
    "down-soft": "#35191C",
    "warn": "#F4B860",
    "warn-soft": "#33260F",
}

# One hue per page, used only on that page's header mark. Greens and reds are
# avoided because they mean up and down everywhere else.
SECTION_COLORS = {
    "market_today": "#3454D1",
    "market_status": "#0E7C86",
    "symbol_operations": "#0E7C86",
    "nse_index_overview": "#0B72B0",
    "surveillance": "#5A55B0",
    "chart_operations": "#6D4AC7",
    "signal_operations": "#B0357F",
    "scanner_operations": "#B4650A",
    "strategy_operations": "#8A4B2A",
    "admin_operations": "#4F5F7D",
}

# Categorical chart series in fixed order, validated for colour-vision
# deficiency against the light and dark surfaces above.
SERIES_LIGHT = (
    "#257DE0", "#F47230", "#00B894", "#F2A600",
    "#EE7FAC", "#008A17", "#6A4CE2", "#EC4647",
)
SERIES_DARK = (
    "#338CED", "#E76624", "#00A888", "#D28E05",
    "#E24D8B", "#0AAC23", "#9887EF", "#EB6263",
)


def is_dark() -> bool:
    """Whether the viewer is using the dark theme."""
    return getattr(st.context.theme, "type", "light") == "dark"


def active_palette() -> dict[str, str]:
    """Palette for code that cannot use CSS variables, such as charts."""
    return DARK if is_dark() else LIGHT


def active_series() -> tuple[str, ...]:
    """Categorical chart colours for the active theme."""
    return SERIES_DARK if is_dark() else SERIES_LIGHT


def mix(color: str, base: str, share: float) -> str:
    """Blend `share` of `color` into `base`, both '#RRGGBB'."""
    pairs = zip(bytes.fromhex(color[1:]), bytes.fromhex(base[1:]), strict=True)
    return "#" + "".join(f"{round(c * share + b * (1 - share)):02X}" for c, b in pairs)


def css_variables(section: str) -> str:
    """Root custom properties for the active theme and page section."""
    values = {
        **active_palette(),
        "section": SECTION_COLORS.get(section, SECTION_COLORS["market_today"]),
    }
    body = "".join(f"--mi-{name}:{value};" for name, value in values.items())
    return f"<style>:root{{{body}}}</style>"
