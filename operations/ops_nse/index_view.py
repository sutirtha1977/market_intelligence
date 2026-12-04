# operations/nse_dashboard/index_view.py

from html import escape

import pandas as pd
import streamlit as st

from services.index.nse_overview_service import get_index_overview

# --------------------------------------------------------------------------
TYPE_ORDER = [
    "Derivative Index",
    "Sectoral Index",
    "Broad Market Index",
]

SORT_OPTIONS = {
    "Symbol (A-Z)": ("Symbol", True),
    "SRT (high to low)": ("SRT", False),
    "SRT (low to high)": ("SRT", True),
    "Closest to ATH": ("%ATH", False),
    "Closest to 52W high": ("%52W", False),
}

AMBER = "#F79009"

# --------------------------------------------------------------------------
# Styles. Uses the app theme variables (--surface, --text, --up, --down ...)
# so the table follows whichever theme is selected in app.py.
# Plain string (not an f-string) so CSS braces need no escaping.
# --------------------------------------------------------------------------
TABLE_CSS = """
<style>
.ix-wrap {
    background: var(--surface, #FFFFFF);
    border: 1px solid var(--border, #E2E6EC);
    border-radius: 6px;
    overflow-x: auto;
}
.ix-table {
    width: 100%;
    border-collapse: collapse;
    font-size: 0.8rem;
    color: var(--text, #0F1A2B);
    font-variant-numeric: tabular-nums;
}
.ix-table thead th {
    padding: 0.55rem 0.9rem;
    text-align: right;
    font-size: 0.64rem;
    font-weight: 600;
    letter-spacing: 0.08em;
    text-transform: uppercase;
    color: var(--text-3, #8793A5);
    background: var(--bg, #F3F5F8);
    border-bottom: 1px solid var(--border-strong, #CBD2DC);
    white-space: nowrap;
}
.ix-table th.l, .ix-table td.l { text-align: left; }
.ix-table tbody td {
    padding: 0.5rem 0.9rem;
    text-align: right;
    border-bottom: 1px solid var(--border, #E2E6EC);
    white-space: nowrap;
}
.ix-table tbody tr:last-child td { border-bottom: 0; }
.ix-table tbody tr:hover td { background: var(--accent-soft, #EAF0FD); }

.ix-sym   { font-weight: 650; letter-spacing: 0.01em; }
.ix-close { font-weight: 600; }
.ix-muted { color: var(--text-3, #8793A5); }

/* SRT: value + range bar (min to max) with a marker at today's value */
.ix-srt { display: inline-flex; align-items: center; gap: 0.6rem; justify-content: flex-end; }
.ix-srt-val { min-width: 2.6rem; font-weight: 650; text-align: right; }
.ix-track {
    position: relative;
    width: 84px;
    height: 4px;
    border-radius: 2px;
    background: var(--border-strong, #CBD2DC);
}
.ix-mark {
    position: absolute;
    top: 50%;
    width: 8px;
    height: 8px;
    border-radius: 50%;
    transform: translate(-50%, -50%);
    border: 2px solid var(--surface, #FFFFFF);
    box-sizing: content-box;
}
.ix-dot { display: inline-block; width: 6px; height: 6px; border-radius: 50%; margin-right: 0.4rem; }

.ix-low  { --c: var(--up, #0E9F6E); }
.ix-mid  { --c: #F79009; }
.ix-high { --c: var(--down, #D92D20); }
.ix-low .ix-srt-val, .ix-mid .ix-srt-val, .ix-high .ix-srt-val { color: var(--c); }
.ix-mark { background: var(--c); }

.ix-p-strong { color: var(--up, #0E9F6E); }
.ix-p-mid    { color: #F79009; }
.ix-p-weak   { color: var(--down, #D92D20); }

.ix-legend {
    display: flex;
    flex-wrap: wrap;
    gap: 1.1rem;
    margin-top: 0.6rem;
    font-size: 0.7rem;
    color: var(--text-3, #8793A5);
}
</style>
"""


# --------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------
def _num(val, decimals=2):
    return "-" if pd.isna(val) else f"{val:,.{decimals}f}"


def _pct_cell(val):
    if pd.isna(val):
        return '<span class="ix-muted">-</span>'
    if val > -2:
        cls = "ix-p-strong"
    elif val > -8:
        cls = "ix-p-mid"
    else:
        cls = "ix-p-weak"
    return f'<span class="{cls}">{val:+.1f}%</span>'


def _srt_class(val):
    if pd.isna(val):
        return ""
    if val < 0.9:
        return "ix-low"
    if val < 1.2:
        return "ix-mid"
    return "ix-high"


def _srt_cell(val, lo, hi):
    if pd.isna(val):
        return '<span class="ix-muted">-</span>'

    bar = ""
    if pd.notna(lo) and pd.notna(hi) and hi > lo:
        pos = min(max((val - lo) / (hi - lo), 0.0), 1.0) * 100
        bar = (
            '<span class="ix-track">'
            f'<span class="ix-mark" style="left:{pos:.1f}%"></span>'
            "</span>"
        )

    return (
        f'<span class="ix-srt {_srt_class(val)}">'
        f'<span class="ix-srt-val">{val:.2f}</span>{bar}'
        "</span>"
    )


def _prepare(df):
    df = df.copy()

    df["Symbol"] = df["Symbol"].astype(str).str.upper()
    df["Type"] = df["Type"].astype(str)

    for col in ["SRT", "Min SRT", "Max SRT", "Close", "ATH", "52W High"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    # Guard against zero / missing reference prices
    ath = df["ATH"].where(df["ATH"] > 0)
    hi52 = df["52W High"].where(df["52W High"] > 0)

    df["%ATH"] = ((df["Close"] - ath) / ath * 100).round(1)
    df["%52W"] = ((df["Close"] - hi52) / hi52 * 100).round(1)

    return df


def _table_html(df):
    rows = []

    for r in df.to_dict("records"):
        rows.append(
            "<tr>"
            f'<td class="l ix-sym">{escape(str(r["Symbol"]))}</td>'
            f'<td class="ix-close">{_num(r["Close"])}</td>'
            f'<td>{_srt_cell(r["SRT"], r["Min SRT"], r["Max SRT"])}</td>'
            f'<td class="ix-muted">{_num(r["Min SRT"])}</td>'
            f'<td class="ix-muted">{_num(r["Max SRT"])}</td>'
            f'<td>{_pct_cell(r["%ATH"])}</td>'
            f'<td>{_pct_cell(r["%52W"])}</td>'
            "</tr>"
        )

    legend = (
        '<div class="ix-legend">'
        '<span><span class="ix-dot" style="background:var(--up,#0E9F6E)"></span>SRT below 0.90</span>'
        f'<span><span class="ix-dot" style="background:{AMBER}"></span>0.90 to 1.20</span>'
        '<span><span class="ix-dot" style="background:var(--down,#D92D20)"></span>1.20 and above</span>'
        "<span>Bar shows today's SRT between its min and max</span>"
        "<span>% ATH / % 52W: distance of close from the high</span>"
        "</div>"
    )

    return (
        TABLE_CSS
        + '<div class="ix-wrap"><table class="ix-table">'
        "<thead><tr>"
        '<th class="l">Symbol</th>'
        "<th>Close</th>"
        "<th>SRT</th>"
        "<th>Min</th>"
        "<th>Max</th>"
        "<th>% ATH</th>"
        "<th>% 52W</th>"
        "</tr></thead><tbody>"
        + "".join(rows)
        + "</tbody></table></div>"
        + legend
    )


# --------------------------------------------------------------------------
def display_index_overview():

    df = get_index_overview()
    if df is None or df.empty:
        st.info("No data available")
        return

    df = _prepare(df)

    data_date = (
        df["Date"].dropna().iloc[0]
        if "Date" in df.columns and df["Date"].notna().any()
        else "N/A"
    )

    available_types = set(df["Type"].dropna().unique())
    types = [t for t in TYPE_ORDER if t in available_types]
    types += sorted(available_types - set(TYPE_ORDER))

    ctl_type, ctl_sort = st.columns([3, 1.2], vertical_alignment="bottom")

    with ctl_type:
        selected_type = st.radio(
            f"Index group  ·  data as of {data_date}",
            options=types,
            index=0,
            horizontal=True,
        )

    with ctl_sort:
        sort_label = st.selectbox("Sort by", list(SORT_OPTIONS))

    df = df[df["Type"] == selected_type]

    if df.empty:
        st.warning("No data for selected type")
        return

    sort_col, ascending = SORT_OPTIONS[sort_label]
    df = df.sort_values(sort_col, ascending=ascending, na_position="last")

    st.html(_table_html(df))