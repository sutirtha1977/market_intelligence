"""Company-profile fields and their formatting."""

import math
from typing import Any

# title -> ((label, column, fallback column...), ...)
SECTIONS: dict[str, tuple[tuple[str, ...], ...]] = {
    "Identity": (
        ("Exchange", "exchange"),
        ("Series", "series"),
        ("Sector", "sectorDisp", "sector"),
        ("Industry", "industryDisp", "industry"),
    ),
    "Market": (
        ("Market cap", "marketCap"),
        ("Beta", "beta"),
        ("52-week high", "fiftyTwoWeekHigh"),
        ("52-week low", "fiftyTwoWeekLow"),
        ("All-time high", "allTimeHigh"),
        ("All-time low", "allTimeLow"),
    ),
    "Valuation": (
        ("Trailing P/E", "trailingPE"),
        ("PEG ratio", "pegRatio"),
        ("Price / book", "priceToBook"),
        ("Book value", "bookValue"),
        ("Trailing EPS", "trailingEps"),
    ),
    "Profitability": (
        ("Return on equity", "returnOnEquity"),
        ("Gross margin", "grossMargins"),
        ("EBITDA margin", "ebitdaMargins"),
        ("Operating margin", "operatingMargins"),
    ),
    "Financial health": (
        ("Current ratio", "currentRatio"),
        ("Quick ratio", "quickRatio"),
        ("Debt / equity", "debtToEquity"),
    ),
    "Growth and cash flow": (
        ("Revenue growth", "revenueGrowth"),
        ("Revenue per share", "revenuePerShare"),
        ("Free cash flow", "freeCashflow"),
        ("Operating cash flow", "operatingCashflow"),
    ),
    "Shares": (
        ("Float", "floatShares"),
        ("Outstanding", "sharesOutstanding"),
        ("Implied outstanding", "impliedSharesOutstanding"),
    ),
}

TEXT_FIELDS = {"exchange", "series", "sector", "sectorDisp", "industry", "industryDisp"}
LARGE_FIELDS = {
    "marketCap", "freeCashflow", "operatingCashflow",
    "floatShares", "sharesOutstanding", "impliedSharesOutstanding",
}
PERCENT_FIELDS = {
    "grossMargins", "ebitdaMargins", "operatingMargins", "revenueGrowth", "returnOnEquity",
}
_SCALES = ((1e12, "T"), (1e9, "B"), (1e6, "M"), (1e3, "K"))


def is_missing(value: Any) -> bool:
    """None, NaN, infinity and blank text all count as missing."""
    if value is None:
        return True
    if isinstance(value, str):
        return not value.strip()
    return isinstance(value, float) and not math.isfinite(value)


def format_large(value: float) -> str:
    """1234567 to 1.23 M."""
    for scale, unit in _SCALES:
        if abs(value) >= scale:
            return f"{value / scale:,.2f} {unit}"
    return f"{value:,.0f}"


def format_field(column: str, value: Any) -> str:
    """Format a profile value according to its column."""
    if is_missing(value):
        return "—"
    if column in TEXT_FIELDS:
        return str(value)
    if column in LARGE_FIELDS:
        return format_large(float(value))
    if column in PERCENT_FIELDS:
        return f"{float(value) * 100:,.2f}%"
    return f"{float(value):,.2f}"


def profile_sections(details: dict[str, Any]) -> list[tuple[str, list[tuple[str, str, str]]]]:
    """Sections with their (label, column, text) rows, skipping missing values."""
    sections = []
    for title, fields in SECTIONS.items():
        rows = []
        for label, *columns in fields:
            column = next((c for c in columns if not is_missing(details.get(c))), None)
            if column:
                rows.append((label, column, format_field(column, details[column])))
        if rows:
            sections.append((title, rows))
    return sections
