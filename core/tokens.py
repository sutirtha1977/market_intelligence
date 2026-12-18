# core/tokens.py - single source of truth for the redesign's colors and type.

FONT = "'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', Arial, sans-serif"

LIGHT = {
    "bg": "#F6F7F9", "surface": "#FFFFFF", "surface_alt": "#F9FAFB",
    "border": "#E4E7EC", "text": "#111827", "text_2": "#4B5563", "muted": "#6B7280",
    "accent": "#3454D1", "accent_dark": "#243B99", "accent_soft": "#E8ECFB",
    "up": "#087F5B", "up_bg": "#E6F4EF", "down": "#C92A2A", "down_bg": "#FBEAEA",
}

# Used from step 3, once the custom HTML stops hard-coding white.
DARK = {
    "bg": "#0B0F17", "surface": "#121826", "surface_alt": "#171F30",
    "border": "#263044", "text": "#E5E7EB", "text_2": "#B6BECC", "muted": "#8B95A7",
    "accent": "#7C93F5", "accent_dark": "#AEBCFA", "accent_soft": "#1D2644",
    "up": "#3DD68C", "up_bg": "#11291F", "down": "#FF6B6B", "down_bg": "#2E1719",
}