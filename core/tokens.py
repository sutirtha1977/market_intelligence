"""Design tokens: the only place colours are defined.

`css_variables()` publishes the active palette as `--mi-*` custom properties
for `core/theme.css`; charts read the same values from `active_palette()`.
Native widgets take their colours from `.streamlit/config.toml`, which mirrors
these values.
"""

import streamlit as st

FONT = "'IBM Plex Sans', -apple-system, BlinkMacSystemFont, 'Segoe UI', Arial, sans-serif"

LIGHT = {
    "bg": "#F2F5F8",
    "surface": "#FFFFFF",
    "surface-alt": "#EEF2F7",
    "border": "#DCE3EC",
    "text": "#0F1F35",
    "text-2": "#43546F",
    "muted": "#586880",
    "nav-text": "#14202F",
    "nav-muted": "#55637A",
    "nav-active": "#14459F",
    "nav-active-bg": "#E5EEFC",
    "accent": "#1B57C9",
    "accent-soft": "#E5EEFC",
    "teal": "#0A7580",
    "teal-soft": "#E0F2F3",
    "up": "#067A55",
    "up-soft": "#E0F3EB",
    "down": "#C22B37",
    "down-soft": "#FBE8EA",
    "warn": "#8F5400",
    "warn-soft": "#FFF0D3",
    # The page header band: the one gradient in the application.
    "band-from": "#0C1F3D",
    "band-to": "#0A5661",
    "band-ink": "#FFFFFF",
    "band-muted": "#BCCDE2",
    "band-up": "#62E2AA",
    "band-down": "#FFBABF",
}

DARK = {
    "bg": "#09111F",
    "surface": "#101B2D",
    "surface-alt": "#17243A",
    "border": "#243452",
    "text": "#E7EEF8",
    "text-2": "#B2C0D6",
    "muted": "#8C9CB8",
    "nav-text": "#E7EEF8",
    "nav-muted": "#B2C0D6",
    "nav-active": "#9CBEFF",
    "nav-active-bg": "#172C50",
    "accent": "#79A7FF",
    "accent-soft": "#172C50",
    "teal": "#4FC8D0",
    "teal-soft": "#0F3138",
    "up": "#3DD68C",
    "up-soft": "#10301F",
    "down": "#FF7D85",
    "down-soft": "#371A22",
    "warn": "#F4B860",
    "warn-soft": "#33260F",
    "band-from": "#10284C",
    "band-to": "#0C4650",
    "band-ink": "#FFFFFF",
    "band-muted": "#BCCDE2",
    "band-up": "#62E2AA",
    "band-down": "#FFBABF",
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


def css_variables() -> str:
    """Root custom properties for the active theme."""
    body = "".join(f"--mi-{name}:{value};" for name, value in active_palette().items())
    return f"<style>:root{{{body}}}</style>"
