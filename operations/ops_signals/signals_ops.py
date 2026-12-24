"""Stored scanner signals: summary, filters and a buy / sell board."""

import pandas as pd
import streamlit as st

from config.db_config import ASSET_CHOICE_MAP
from core.components import Stat, empty_state, section_title, signed_tone, stat_strip
from operations.common.queries import scanner_signals, to_csv
from services.scanners.registry import scanner_title

MAX_DAYS = 180

_COLUMNS = {
    "Symbol": st.column_config.TextColumn(pinned=True, width=112),
    "Date": st.column_config.DateColumn(format="DD MMM YYYY", width=104),
    "Age": st.column_config.NumberColumn(format="%dd", width=56),
    "TF": st.column_config.TextColumn("Bar", width=56, help="Timeframe of the signal bar"),
    "Change": st.column_config.NumberColumn(
        format="%+.2f%%", width="small", help="Price change on the signal bar"
    ),
    "Since": st.column_config.NumberColumn(
        "Since signal", format="%+.2f%%", width="small",
        help="Latest daily close compared with the signal close",
    ),
    "RSI D": st.column_config.ProgressColumn(
        "RSI 9 daily", min_value=0, max_value=100, format="%.0f", width="small"
    ),
    "RSI W": st.column_config.ProgressColumn(
        "RSI 9 weekly", min_value=0, max_value=100, format="%.0f", width="small"
    ),
}


def board_table(signals: pd.DataFrame, today: pd.Timestamp) -> pd.DataFrame:
    """Reduce the full signal frame to the columns a trader scans."""
    dates = pd.to_datetime(signals["signal_date"])
    entry = signals["signal_close"].astype(float)
    return pd.DataFrame({
        "Symbol": signals["symbol"],
        "Scanner": signals["scanner_name"].map(scanner_title),
        "Date": dates.dt.date,
        "Age": (today - dates).dt.days,
        "Since": (signals["daily_close"].astype(float) / entry.where(entry > 0) - 1) * 100,
        "TF": signals["signal_timeframe"],
        "Change": signals["signal_pct_price_change"].astype(float),
        "RSI D": signals["daily_rsi_9"].astype(float),
        "RSI W": signals["weekly_rsi_9"].astype(float),
    })


def _board(side: str, table: pd.DataFrame) -> None:
    with st.container(key=f"panel_signals_{side.lower()}"):
        section_title(f"{side} signals", f"{len(table)} matching")
        if table.empty:
            st.caption("No signals match these filters.")
            return
        st.dataframe(
            table, hide_index=True, height=480, column_config=_COLUMNS,
            key=f"signals_{side}", alt=f"{side} signals",
        )


def handle_signals_operations() -> None:
    with st.container(key="panel_signal_filters"):
        asset_col, scanner_col, frame_col, days_col = st.columns(
            [1.1, 2, 1.2, 1.5], gap="medium"
        )
        asset_key = ASSET_CHOICE_MAP[
            asset_col.selectbox("Market", list(ASSET_CHOICE_MAP), key="signals_asset")
        ]
        try:
            signals = scanner_signals(asset_key)
        except Exception as exc:
            st.error(f"Signals could not be read. {exc}")
            return
        # Empty filters mean "everything", so nothing needs to be deselected.
        scanners = scanner_col.multiselect(
            "Scanner", sorted(signals["scanner_name"].unique()), format_func=scanner_title,
            placeholder="All scanners", key=f"signals_scanners_{asset_key}",
        )
        frames = frame_col.multiselect(
            "Bar", sorted(signals["signal_timeframe"].unique()),
            placeholder="All bars", key=f"signals_frames_{asset_key}",
        )
        days = days_col.slider("Signals from the last (days)", 1, MAX_DAYS, MAX_DAYS, key="signals_days")

    if signals.empty:
        empty_state(
            "No signals in the last six months",
            "Run a scan on the Scanners page. Its signals are stored and shown here.",
            "notifications",
        )
        return

    today = pd.Timestamp.today().normalize()
    keep = pd.to_datetime(signals["signal_date"]) >= today - pd.Timedelta(days=days)
    if scanners:
        keep &= signals["scanner_name"].isin(scanners)
    if frames:
        keep &= signals["signal_timeframe"].isin(frames)
    view = signals[keep]

    table = board_table(view, today)
    buys, sells = table[view["scanner_bias"] == "Buy"], table[view["scanner_bias"] == "Sell"]
    total = len(buys) + len(sells)
    net = (len(buys) - len(sells)) / total * 100 if total else 0.0
    newest = view["signal_date"].max() if len(view) else None
    stat_strip([
        Stat("Buy signals", f"{len(buys):,}", f"{buys['Symbol'].nunique()} symbols", tone="up"),
        Stat("Sell signals", f"{len(sells):,}", f"{sells['Symbol'].nunique()} symbols", tone="down"),
        Stat(
            "Net bias",
            "—" if not total else f"{net:+.0f}%" if net else "0%",
            "buys minus sells, as a share of all",
            tone=signed_tone(net),
        ),
        Stat("Newest signal", f"{newest:%d %b %Y}" if newest else "—",
             f"{int((table['Date'] == newest).sum())} on that date" if newest else ""),
    ])

    left, right = st.columns(2, gap="medium")
    with left:
        _board("Buy", buys)
    with right:
        _board("Sell", sells)

    with st.expander("All columns", icon=":material/table:"):
        st.dataframe(view, hide_index=True, alt="Stored scanner signals, all columns")
        st.download_button(
            "Download CSV", lambda: to_csv(view), "scanner_signals.csv", "text/csv",
            icon=":material/download:", on_click="ignore",
        )
