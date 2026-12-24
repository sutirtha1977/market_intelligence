# operations/ops_scanners/scanner_ops.py

import html
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Callable

import pandas as pd
import streamlit as st
from streamlit_option_menu import option_menu

from config.db_config import ASSET_CHOICE_MAP
from core.styles import COLOR_MAP, DEFAULT_ACCENT, FONT_FAMILY, THEME
from core.ui_helpers import action_button
from core.widgets import get_horizontal_internal_tab_styles
from operations.ops_scanners.signal_chart import render_chart_pane, summary_strip
from services.scanners.future_short.future_short_entry_engine import future_short_entry_engine
from services.scanners.momentum_buy.momentum_buy_entry_engine import momentum_buy_entry_engine
from services.scanners.weekly_long.weekly_long_entry_engine import weekly_long_entry_engine

RUN_LABEL = "Run scan"
DATE_COLUMNS = ("signal_date", "Signal Date", "Date")
SYMBOL_COLUMNS = ("symbol", "Symbol", "ticker", "Ticker", "Stock", "stock")
SYMBOL_ID_COLUMNS = ("symbol_id", "ID", "Symbol ID")

# ---------------------------------------------------------------- style

PAGE_STYLE = """
<style>
html, body, [class*="st-"], .stMarkdown, button, input { font-family: __FONT__; }
/* keep Streamlit's icon font */
[data-testid="stIconMaterial"], span[class*="material-symbols"], span[class*="material-icons"],
[data-testid="stExpander"] summary span[class*="material"] {
  font-family: "Material Symbols Rounded", "Material Symbols Outlined", "Material Icons" !important; }
.block-container { max-width: 1600px; }

.sc-head { display: flex; align-items: center; flex-wrap: wrap; gap: .25rem .7rem; margin: .2rem 0 .8rem; }
.sc-title { font-size: 1.25rem; font-weight: 650; color: __TEXT__; }
.sc-chip { padding: .12rem .6rem; border-radius: 999px; font-size: .75rem; font-weight: 600;
  color: var(--sc-ink); background: var(--sc-soft); }
.sc-desc { flex-basis: 100%; max-width: 70ch; font-size: .88rem; color: __TEXT_2__; }

.st-key-scanner_bar, div[data-testid="stExpander"] {
  background: __SURFACE__; border-color: __BORDER__; border-radius: 10px; }
.st-key-scanner_bar { box-shadow: __SHADOW__; }
.st-key-scanner_run, .st-key-scanner_run [data-testid="stElementContainer"],
.st-key-scanner_run [data-testid="stButton"] { width: 100% !important; }
.st-key-scanner_run button { width: 100% !important; height: 2.5rem; white-space: nowrap;
  font-weight: 600; border: none !important; border-radius: 8px; background: var(--sc-accent) !important; }
.st-key-scanner_run button, .st-key-scanner_run button p { color: #fff !important; }
.st-key-scanner_run button:hover { background: var(--sc-ink) !important; }
.st-key-scanner_run button:focus-visible { outline: 2px solid var(--sc-ink); outline-offset: 2px; }

.sc-rules-note { font-size: .85rem; color: __TEXT_2__; }
.sc-rules { columns: 2; column-gap: 2.5rem; margin: 0; }
.sc-rules li { break-inside: avoid; font-size: .84rem; padding: .2rem 0; color: __TEXT__; }
.sc-rules li::marker { color: var(--sc-accent); content: "✓  "; }
@media (max-width: 900px) { .sc-rules { columns: 1; } }

.sc-strip { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 1px;
  margin: .5rem 0 .9rem; overflow: hidden; border: 1px solid __BORDER__; border-radius: 10px;
  background: __BORDER__; box-shadow: __SHADOW__; }
.sc-cell { padding: .7rem 1rem; background: __SURFACE__; }
.sc-label, .sc-meta { font-size: .78rem; font-weight: 500; color: __TEXT_2__; }
.sc-meta { text-align: right; padding-bottom: .45rem; }
.sc-val { font-size: 1.15rem; font-weight: 650; font-variant-numeric: tabular-nums; color: __TEXT__; }
.sc-cell:first-child .sc-val { font-size: 1.7rem; line-height: 1.25; color: var(--sc-ink); }

.sc-empty { margin-top: .5rem; padding: 2.6rem 1rem; text-align: center; font-size: .9rem;
  color: __TEXT_2__; background: __SURFACE__; border: 1px dashed __BORDER__; border-radius: 10px; }
.sc-empty b { display: block; font-size: 1rem; color: __TEXT__; }
div[data-testid="stDataFrame"] { border: 1px solid __BORDER__; border-radius: 10px; overflow: hidden; }
</style>
"""


@dataclass(frozen=True)
class Tone:
    accent: str
    soft: str
    ink: str


TONE_WEEKLY = Tone(DEFAULT_ACCENT.main, DEFAULT_ACCENT.soft, DEFAULT_ACCENT.dark)
TONE_MOMENTUM = Tone(COLOR_MAP["ai-accent"], COLOR_MAP["ai-accent-bg"], COLOR_MAP["violet-90"])
TONE_SHORT = Tone(COLOR_MAP["bearish"], COLOR_MAP["bearish-bg"], COLOR_MAP["red-90"])


def inject_css(tone: Tone) -> None:
    css = PAGE_STYLE
    for token, value in {
        "__FONT__": FONT_FAMILY,
        "__TEXT__": THEME["text"],
        "__TEXT_2__": THEME["text_secondary"],
        "__BORDER__": THEME["border"],
        "__SURFACE__": THEME["surface"],
        "__SHADOW__": THEME["card_shadow"],
    }.items():
        css = css.replace(token, value)
    css += (
        f"<style>:root {{ --sc-accent: {tone.accent}; "
        f"--sc-soft: {tone.soft}; --sc-ink: {tone.ink}; }}</style>"
    )
    if hasattr(st, "html"):
        st.html(css)
    else:
        st.markdown(css, unsafe_allow_html=True)


# ---------------------------------------------------------------- scanners

@dataclass(frozen=True)
class Scanner:
    key: str
    title: str
    icon: str
    side: str
    description: str
    run: Callable[..., Any]
    tone: Tone
    conditions: tuple[str, ...]
    weekly_only: bool = False


SCANNERS = (
    Scanner(
        "weekly", "Weekly Long", "calendar-week", "Long",
        "Weekly trend pullback with a rising average and improving RSI momentum.",
        weekly_long_entry_engine, TONE_WEEKLY,
        (
            "Weekly Close > SMA(20)", "Weekly Close > SMA(50)",
            "Weekly Close > SMA(100)", "Weekly Close > SMA(200)",
            "Weekly Low ≤ Lowest Low of Previous 4 Weeks",
            "SMA(20) is rising – Current SMA(20) > SMA(20) from 2 weeks ago",
            "Weekly Close ≥ Previous Week Close", "RSI(3) > RSI(9)",
            "RSI(9) > EMA(RSI(9), 3)", "EMA(RSI(9), 3) > WMA(RSI(9), 21)",
            "RSI(3) > 50", "Weekly Price Change < 10%",
            "India equities only: Weekly Close ≥ ₹100",
            "India equities only: Market cap > ₹500 Cr",
        ),
        weekly_only=True,
    ),
    Scanner(
        "momentum", "Momentum", "speedometer2", "Long",
        "Weekly close crossing above the 20-week average as RSI momentum turns up.",
        momentum_buy_entry_engine, TONE_MOMENTUM,
        (
            "Previous Weekly Close ≤ Previous Weekly SMA(20)",
            "Current Weekly Close > Current Weekly SMA(20)", "RSI(3) > RSI(9)",
            "RSI(9) / EMA(RSI(9), 3) < 1.2", "EMA(RSI(9), 3) > WMA(RSI(9), 21)",
            "WMA(RSI(9), 21) between 30 and 50", "RSI(10) EMA(21) < 90",
            "Relative Strength (RS) > 0",
            "Relative Strength (RS) > Relative Strength Moving Average",
            "Relative Strength Moving Average is rising", "Weekly Close ≥ 100",
        ),
    ),
    Scanner(
        "future_sell", "Future Short", "graph-down-arrow", "Short",
        "Weekly RSI turning down through its 21-period average, with negative relative strength.",
        future_short_entry_engine, TONE_SHORT,
        (
            "Previous Weekly RSI(9) > Previous Weekly WMA(RSI(9), 21)",
            "Current Weekly RSI(9) < Current Weekly WMA(RSI(9), 21)",
            "Current Weekly WMA(RSI(9), 21) < Previous Weekly WMA(RSI(9), 21)",
            "Relative Strength (RS) < 0",
            "Weekly Close ≥ 100 (India equity only)",
        ),
    ),
)


# ---------------------------------------------------------------- results

def _empty_state(title: str, text: str) -> None:
    st.markdown(
        f'<div class="sc-empty"><b>{html.escape(title)}</b>{html.escape(text)}</div>',
        unsafe_allow_html=True,
    )


def _column_config(date_col: str | None) -> dict[str, Any]:
    number = st.column_config.NumberColumn
    text = st.column_config.TextColumn
    config = {
        name: number(label, format="localized", width="small")
        for name, label in (
            ("signal_open", "Signal open"), ("signal_high", "Signal high"),
            ("signal_low", "Signal low"), ("signal_close", "Signal close"),
        )
    }
    config["ID"] = number("Symbol ID", format="localized", width="small", pinned=True)
    config["Symbol"] = text(width="small", pinned=True)
    config["Signal Timeframe"] = text("Timeframe", width="small")
    config["Sector"] = text(width="medium")
    config["Market Cap (Cr)"] = number(
        "Market cap (Cr)", format="localized", width="medium",
        help="Market capitalization in crore rupees.",
    )
    if date_col:
        config[date_col] = st.column_config.DateColumn(
            "Signal date", format="DD-MMM-YYYY", width=120, pinned=True
        )
    return config


def _show_signals(scanner: Scanner, data: pd.DataFrame) -> None:
    table = data.rename(columns=lambda c: str(c).strip())
    date_col = next((c for c in DATE_COLUMNS if c in table.columns), None)
    symbol_col = next((c for c in SYMBOL_COLUMNS if c in table.columns), None)
    id_col = next((c for c in SYMBOL_ID_COLUMNS if c in table.columns), None)

    if date_col:
        table[date_col] = pd.to_datetime(
            table[date_col].astype(str).str.strip(), format="%d-%b-%Y", errors="coerce"
        )
        table = table.sort_values(date_col, ascending=False, kind="stable")
    has_dates = bool(date_col) and table[date_col].notna().any()

    head_year, head_meta, head_export = st.columns(
        [1.2, 3.8, 1.2], gap="medium", vertical_alignment="bottom"
    )
    ran_at = st.session_state.get(f"scanner_{scanner.key}_ran_at")
    if ran_at:
        head_meta.markdown(
            f'<div class="sc-meta">Last run {html.escape(ran_at)}</div>',
            unsafe_allow_html=True,
        )

    year = "all"
    if has_dates:
        current = datetime.now().year
        years = sorted(table[date_col].dropna().dt.year.unique(), reverse=True)
        year = head_year.selectbox(
            "Signal year",
            [str(current), *(str(y) for y in years if y != current)],
            key=f"{scanner.key}_signal_year",
        )
        table = table.loc[table[date_col].dt.year == int(year)]
        if table.empty:
            _empty_state(f"No signals in {year}", "Choose another year to see its signals.")
            return

    head_export.download_button(
        "Download CSV",
        table.to_csv(index=False).encode("utf-8"),
        file_name=f"{scanner.key}_signals_{year}.csv",
        mime="text/csv",
        key=f"{scanner.key}_download",
        width="stretch",
    )

    cells = [("Signals", f"{len(table):,}")]
    if symbol_col:
        cells.append(("Unique symbols", f"{table[symbol_col].nunique():,}"))
    if has_dates:
        cells.append(("Latest signal", table[date_col].max().strftime("%d-%b-%Y")))
        cells.append(("Earliest signal", table[date_col].min().strftime("%d-%b-%Y")))
    st.markdown(summary_strip(cells), unsafe_allow_html=True)

    signals_pane, chart_pane = st.columns([0.9, 3.1], gap="medium")

    with signals_pane:
        st.markdown("#### Signals")
        selection = st.dataframe(
            table,
            width="stretch",
            height=860,
            hide_index=True,
            column_config=_column_config(date_col),
            on_select="rerun",
            selection_mode="single-row",
            key=f"{scanner.key}_signals_{year}_{ran_at or 'not-run'}",
            alt=f"{scanner.title} scanner signals",
        )

    rows = selection.selection.rows
    signal = table.iloc[rows[0]] if rows and rows[0] < len(table) else None
    picked = signal is not None

    with chart_pane:
        render_chart_pane(
            signal,
            symbol=str(signal[symbol_col]) if picked and symbol_col else None,
            symbol_id=signal[id_col] if picked and id_col else None,
            signal_date=signal[date_col] if picked and date_col else None,
            asset_key=st.session_state.get(f"{scanner.key}_results_asset_key"),
            side=scanner.side,
            key_prefix=f"{scanner.key}_{year}",
        )


def render_results(scanner: Scanner) -> None:
    data = st.session_state.get(f"scanner_{scanner.key}_results")
    if data is None:
        _empty_state("Run a scan to see signals", f"Set the options above, then select {RUN_LABEL}.")
        return

    # Engines may return (backtest_df, display_df): show the second
    if isinstance(data, tuple):
        data = data[1] if len(data) > 1 else (data[0] if data else None)

    if not isinstance(data, pd.DataFrame) or data.empty:
        _empty_state("No signals found", "Try an earlier start year or a longer lookback.")
        return

    try:
        _show_signals(scanner, data)
    except Exception as e:
        st.error(f"Couldn't show the signals: {e}. Run the scan again.")


# ---------------------------------------------------------------- page

def render_scanner(scanner: Scanner) -> None:
    st.markdown(
        f'<div class="sc-head"><span class="sc-title">{html.escape(scanner.title)}</span>'
        f'<span class="sc-chip">{scanner.side} signals</span>'
        f'<div class="sc-desc">{html.escape(scanner.description)}</div></div>',
        unsafe_allow_html=True,
    )

    with st.container(border=True, key="scanner_bar"):
        asset_col, year_col, lookback_col, run_col = st.columns(
            [1.6, 1, 1, 1.3], gap="medium", vertical_alignment="bottom"
        )
        choices = list(ASSET_CHOICE_MAP)
        choice = asset_col.selectbox(
            "Asset type",
            choices[:1] if scanner.weekly_only else choices,
            key=f"{scanner.key}_asset_type",
        )
        current = datetime.now().year
        start_year = year_col.number_input(
            "Start year", 2000, current, current, key=f"{scanner.key}_start_year"
        )
        lookback = lookback_col.number_input(
            "Lookback years", 1, 20, 1, key=f"{scanner.key}_lookback_years"
        )

        def task():
            asset_key = ASSET_CHOICE_MAP[choice]
            st.session_state[f"scanner_{scanner.key}_results"] = scanner.run(
                asset_type=asset_key,
                start_year=int(start_year),
                lookback_years=int(lookback),
            )
            st.session_state[f"{scanner.key}_results_asset_key"] = asset_key
            st.session_state[f"scanner_{scanner.key}_ran_at"] = (
                datetime.now().strftime("%d-%b-%Y %H:%M")
            )
            st.session_state["scanner_backtest_message"] = f"{scanner.title} completed"

        with run_col, st.container(key="scanner_run"):
            action_button(RUN_LABEL, task)

    with st.expander(f"Scan rules ({len(scanner.conditions)})"):
        items = "".join(f"<li>{html.escape(c)}</li>" for c in scanner.conditions)
        st.markdown(
            '<div class="sc-rules-note">A signal matches when all conditions are true.</div>'
            f'<ul class="sc-rules">{items}</ul>',
            unsafe_allow_html=True,
        )

    render_results(scanner)


def handle_scanner_operations():
    st.session_state.setdefault("scanner_backtest_message", None)

    choice = option_menu(
        menu_title=None,
        options=[s.title for s in SCANNERS],
        icons=[s.icon for s in SCANNERS],
        menu_icon="clipboard-data",
        default_index=0,
        orientation="horizontal",
        styles=get_horizontal_internal_tab_styles(),
    )
    scanner = next(s for s in SCANNERS if s.title == choice)

    inject_css(scanner.tone)
    render_scanner(scanner)