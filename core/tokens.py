# core/tokens.py - single source of truth for the redesign's colors and type.

FONT = "'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', Arial, sans-serif"

LIGHT = {
    "bg": "#F6F7F9", "surface": "#FFFFFF", "surface_alt": "#F9FAFB",
    "border": "#E4E7EC", "text": "#111827", "text_2": "#4B5563", "muted": "#6B7280",
    "accent": "#3454D1", "accent_dark": "#243B99", "accent_soft": "#E8ECFB",
    "up": "#087F5B", "up_bg": "#E6F4EF", "down": "#C92A2A", "down_bg": "#FBEAEA",
    "sidebar": "#FFFFFF", "sidebar_surface": "#F9FAFB",
    "sidebar_text": "#344054", "sidebar_muted": "#667085",
}

DARK = {
    "bg": "#0B0F17", "surface": "#121826", "surface_alt": "#171F30",
    "border": "#263044", "text": "#E5E7EB", "text_2": "#B6BECC", "muted": "#8B95A7",
    "accent": "#7C93F5", "accent_dark": "#AEBCFA", "accent_soft": "#1D2644",
    "up": "#3DD68C", "up_bg": "#11291F", "down": "#FF6B6B", "down_bg": "#2E1719",
    "sidebar": "#0E1525", "sidebar_surface": "#141D31",
    "sidebar_text": "#D8E0EF", "sidebar_muted": "#8B98B2",
}


def css_variables(theme_type: str) -> str:
    """Return the active palette as CSS variables for custom UI components."""
    palette = DARK if theme_type == "dark" else LIGHT
    names = {
        "bg": "mi-bg",
        "surface": "mi-surface",
        "surface_alt": "mi-surface-alt",
        "border": "mi-border",
        "text": "mi-text",
        "text_2": "mi-text-secondary",
        "muted": "mi-text-muted",
        "accent": "mi-accent",
        "accent_dark": "mi-accent-dark",
        "accent_soft": "mi-accent-soft",
        "up": "mi-up",
        "up_bg": "mi-up-bg",
        "down": "mi-down",
        "down_bg": "mi-down-bg",
        "sidebar": "mi-sidebar",
        "sidebar_surface": "mi-sidebar-surface",
        "sidebar_text": "mi-sidebar-text",
        "sidebar_muted": "mi-sidebar-muted",
    }
    variables = "\n".join(
        f"    --{css_name}: {palette[name]};"
        for name, css_name in names.items()
    )
    aliases = """
    --bg: var(--mi-bg);
    --surface: var(--mi-surface);
    --surface-alt: var(--mi-surface-alt);
    --border: var(--mi-border);
    --border-strong: var(--mi-border);
    --text: var(--mi-text);
    --text-2: var(--mi-text-secondary);
    --text-3: var(--mi-text-muted);
    --accent-soft: var(--mi-accent-soft);
    --up: var(--mi-up);
    --down: var(--mi-down);
    """
    return f"<style>:root {{\n{variables}\n{aliases}\n}}</style>"