# core/styles.py
from string import Template
from typing import NamedTuple

from core.tokens import FONT, LIGHT as T

# ==========================================================
# GLOBAL TYPOGRAPHY
# ==========================================================

FONT_FAMILY = FONT

FONT_SIZE = "14px"

CARD_SHADOW = "0 1px 3px rgba(16, 24, 40, 0.06)"

CARD_SHADOW_HOVER = "0 4px 12px rgba(16, 24, 40, 0.10)"

FONT_SIZES = {
    "xsmall": ".82rem",
    "small": ".85rem",
    "compact": ".9rem",
    "compact_emphasis": ".92rem",
    "body_small": ".95rem",
    "base": "1rem",
    "heading_small": "1.05rem",
    "heading": "1.15rem",
    "title": "1.2rem",
    "icon": "1.25rem",
    "display": "1.8rem",
}

FONT_WEIGHTS = {
    "medium": "500",
    "semibold": "600",
    "bold": "700",
    "extrabold": "800",
}

SHADOWS = {
    "row": "0 3px 10px rgba(15, 23, 42, .05)",
    "card": "0 4px 14px rgba(15, 23, 42, .06)",
    "card_hover": "0 8px 20px rgba(15, 23, 42, .10)",
    "badge_success": "0 4px 10px rgba(5, 150, 105, .35)",
    "badge_error": "0 4px 10px rgba(220, 38, 38, .35)",
    "button": "0 6px 16px rgba(79, 70, 229, .35)",
    "large_card": "0 6px 20px rgba(15, 23, 42, .07)",
    "large_card_hover": "0 10px 26px rgba(15, 23, 42, .11)",
    "accent": "0 6px 14px color-mix(in srgb, var(--accent, #2563EB) 35%, transparent)",
    "accent_focus": "0 0 0 3px color-mix(in srgb, var(--accent, #2563EB) 22%, transparent)",
    "accent_hover": "0 10px 20px color-mix(in srgb, var(--accent, #2563EB) 40%, transparent)",
    "accent_tab": "0 6px 14px color-mix(in srgb, {accent} 28%, transparent)",
}


# ==========================================================
# COLOR SYSTEM
# Modern Financial Analytics Theme
# ==========================================================

COLOR_MAP = {

    # ======================================================
    # CORE BLUE SCALE
    # Primary brand and navigation
    # ======================================================

    "blue-90": "#101B33",
    "blue-80": "#1E3A8A",
    "blue-70": "#1D4ED8",
    "blue-60": "#2563EB",
    "blue-50": "#3B82F6",
    "blue-30": "#BFDBFE",
    "blue-100": "#DBEAFE",
    "blue-500": "#3B82F6",
    "blue-600": "#2563EB",
    "blue-700": "#1D4ED8",

    # ======================================================
    # TEAL SCALE
    # Secondary brand and analytics
    # ======================================================

    "teal-90": "#134E4A",
    "teal-70": "#0F766E",
    "teal-50": "#0D9488",
    "teal-30": "#99F6E4",

    # ======================================================
    # VIOLET SCALE
    # AI and strategy modules
    # ======================================================

    "violet-90": "#4C1D95",
    "violet-70": "#7C3AED",
    "violet-50": "#8B5CF6",
    "violet-30": "#DDD6FE",
    "violet-500": "#8B5CF6",
    "violet-600": "#7C3AED",
    "violet-700": "#6D28D9",

    # ======================================================
    # GREEN SCALE
    # Bullish / positive
    # ======================================================

    "green-90": "#14532D",
    "green-70": "#16A34A",
    "green-50": "#22C55E",
    "green-40": "#86EFAC",
    "green-30": "#DCFCE7",

    "emerald-500": "#10B981",
    "emerald-600": "#059669",
    "green-highlight": "#34D399",
    "success-dark": "#047857",

    # ======================================================
    # RED SCALE
    # Bearish / negative
    # ======================================================

    "red-90": "#991B1B",
    "red-70": "#DC2626",
    "red-50": "#EF4444",
    "red-30": "#FECACA",
    "red-highlight": "#F87171",
    "error-dark": "#B91C1C",
    "red-80": "#B91C1C",

    "rose-500": "#F43F5E",
    "rose-600": "#E11D48",

    # ======================================================
    # ORANGE SCALE
    # ======================================================

    "orange-90": "#9A3412",
    "orange-70": "#EA580C",
    "orange-50": "#FB923C",
    "orange-30": "#FED7AA",

    # ======================================================
    # YELLOW SCALE
    # ======================================================

    "yellow-90": "#92400E",
    "yellow-70": "#D97706",
    "yellow-50": "#FACC15",
    "yellow-30": "#FEF3C7",
    "cyan-70": "#0891B2",

    # ======================================================
    # NEUTRAL SCALE
    # ======================================================

    "gray-90": "#0F172A",
    "gray-80": "#1E293B",
    "gray-70": "#475569",
    "gray-50": "#94A3B8",
    "gray-30": "#CBD5E1",
    "gray-20": "#E2E8F0",
    "gray-10": "#F1F5F9",
    "gray-5": "#F8FAFC",
    "gray-0": "#FFFFFF",
    "gray-15": "#E5E7EB",
    "blue-20": "#C7D2FE",

    # ======================================================
    # SEMANTIC COLORS
    # ======================================================

    "primary": T["accent"],
    "primary-light": T["accent_soft"],

    "success": "#16A34A",
    "success-light": "#DCFCE7",

    "error": "#DC2626",
    "error-light": "#FEE2E2",

    "warning": "#D97706",
    "warning-light": "#FEF3C7",

    "info": "#2563EB",
    "info-light": "#DBEAFE",

    # ======================================================
    # FINANCIAL MARKET COLORS
    # ======================================================

    "bullish": T["up"],
    "bullish-bg": T["up_bg"],

    "bearish": T["down"],
    "bearish-bg": T["down_bg"],
    "negative-surface": "#FFFBFB",

    "neutral": "#64748B",
    "neutral-bg": "#F1F5F9",

    "ai-accent": "#7C3AED",
    "ai-accent-bg": "#EDE9FE",

    "signal-buy": "#16A34A",
    "signal-sell": "#DC2626",
    "signal-hold": "#D97706",

    # ======================================================
    # BACKGROUNDS
    # ======================================================

    "app-bg": T["bg"],
    "bg-light": "#FFFFFF",
    "bg-surface": T["surface_alt"],
    "bg-card": T["surface"],
    "card-bg": "#FFFFFF",

    # ======================================================
    # SIDEBAR
    # ======================================================

    "sidebar-bg": "#101B33",
    "sidebar-hover": "#1E3357",
    "sidebar-active": "#2563EB",

    # ======================================================
    # TEXT
    # ======================================================

    "text-primary": T["text"],
    "text-secondary": T["text_2"],
    "text-muted": T["muted"],
    "text-strong": "#334155",
    "text-inverse": "#FFFFFF",

    "text-sidebar": "#CBD5E1",
    "text-sidebar-active": "#FFFFFF",

    # ======================================================
    # BORDERS
    # ======================================================

    "card-border": T["border"],

    "border-muted": "#CBD5E1",
    "border-light": T["border"],
    "border-subtle": "#CBD5E1",
    "border-dark": "#334155",

    # ======================================================
    # TABLES
    # ======================================================

    "table-row-alt": "#F8FAFC",
    "table-header": "#EAF1FB",
    "table-border": "#E2E8F0",

    # ======================================================
    # HOVER / INTERACTION
    # ======================================================

    "hover-blue": "#EFF6FF",
    "hover-bg": "#EFF6FF",

    # ======================================================
    # TABS
    # ======================================================

    "tab": "#2563EB",
    "tab-active": "#2563EB",
    "tab-inactive": "#64748B",

    # ======================================================
    # BASIC
    # ======================================================

    "black": "#000000",
    "white": "#FFFFFF",

    # ======================================================
    # GRADIENTS
    # ======================================================

    "primary-gradient": (
        "linear-gradient(135deg, #2563EB 0%, #0D9488 100%)"
    ),

    "secondary-gradient": (
        "linear-gradient(135deg, #0D9488 0%, #38BDF8 100%)"
    ),

    "accent-gradient": (
        "linear-gradient(135deg, #7C3AED 0%, #2563EB 100%)"
    ),

    "success-gradient": (
        "linear-gradient(135deg, #16A34A 0%, #0D9488 100%)"
    ),

    "warning-gradient": (
        "linear-gradient(135deg, #D97706 0%, #F59E0B 100%)"
    ),

    "danger-gradient": (
        "linear-gradient(135deg, #DC2626 0%, #F97316 100%)"
    ),
}


class Accent(NamedTuple):
    main: str
    dark: str
    soft: str
    end: str


THEME = {
    "background": COLOR_MAP["app-bg"],
    "surface": COLOR_MAP["gray-0"],
    "primary": COLOR_MAP["primary"],
    "text": COLOR_MAP["text-primary"],
    "text_secondary": COLOR_MAP["text-secondary"],
    "text_muted": COLOR_MAP["text-muted"],
    "border": COLOR_MAP["border-light"],
    "card_shadow": CARD_SHADOW,
    "card_shadow_hover": CARD_SHADOW_HOVER,
    "up": COLOR_MAP["bullish"],
    "up_bg": COLOR_MAP["bullish-bg"],
    "down": COLOR_MAP["bearish"],
    "down_bg": COLOR_MAP["bearish-bg"],
    "side_top": COLOR_MAP["white"],
    "side_mid": COLOR_MAP["gray-5"],
    "side_bottom": "#F1F5FF",
    "side_text": COLOR_MAP["gray-70"],
    "side_muted": COLOR_MAP["gray-50"],
}

# Keep section accents together so both app entrypoints and reusable widgets
# stay visually consistent.
_DEFAULT_ACCENT = Accent(T["accent"], T["accent_dark"], T["accent_soft"], T["accent"])
_SECTION_NAMES = (
    "home",
    "global_overview",
    "usa_equity",
    "india_equity",
    "nse_index_overview",
    "derivative_dashboard",
    "signal_operations",
    "scanner_operations",
    "backtesting_operations",
    "playground",
    "admin_operations",
)
SECTION_ACCENTS: dict[str, Accent] = {
    name: _DEFAULT_ACCENT for name in _SECTION_NAMES
}
DEFAULT_ACCENT = _DEFAULT_ACCENT

CSS_STYLE_TOKENS = {
    **{key.replace("-", "_"): value for key, value in COLOR_MAP.items()},
    **THEME,
    **{f"font_{key}": value for key, value in FONT_SIZES.items()},
    **{f"weight_{key}": value for key, value in FONT_WEIGHTS.items()},
    **{f"shadow_{key}": value for key, value in SHADOWS.items()},
    "font_family": FONT_FAMILY,
    "font_size": FONT_SIZE,
}


def resolve_css_style_tokens(css_template: str) -> str:
    """Resolve shared style placeholders in a CSS template."""
    return Template(css_template).substitute(CSS_STYLE_TOKENS)


def get_color(key: str, fallback: str) -> str:
    """Return a palette color, falling back when an optional key is absent."""
    return COLOR_MAP.get(key, fallback)


def get_section_accent(menu: str) -> Accent:
    """Return a section accent or the standard equity accent."""
    return SECTION_ACCENTS.get(menu, SECTION_ACCENTS["india_equity"])


def get_accent_css(menu: str) -> str:
    """Build root CSS variables for the active section accent."""
    main, dark, soft, end = get_section_accent(menu)
    red, green, blue = (int(main[index:index + 2], 16) for index in (1, 3, 5))

    return f"""
    <style>
    :root {{
        --accent: {main};
        --accent-dark: {dark};
        --accent-soft: {soft};
        --accent-end: {end};
        --accent-shadow: rgba({red}, {green}, {blue}, 0.35);
    }}
    </style>
    """

# ==========================================================
# END OF DESIGN SYSTEM
# ==========================================================
