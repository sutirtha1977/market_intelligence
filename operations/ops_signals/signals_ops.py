# operations/ops_signals/signals_ops.py
# Scanner signals: summary strip, filters, then a Buy | Sell board.

import pandas as pd
import streamlit as st

from config.db_config import ASSET_CHOICE_MAP
from config.logger import log
from services.signals.signals_data_service import fetch_scanner_signals_with_latest_data

# bias text -> side. Adjust here if your scanner_bias uses other words.
_BUY_WORDS = ("buy", "bull", "long")
_SELL_WORDS = ("sell", "bear", "short")

_CSS = """<style>
.sg-sum{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px;margin:4px 0 14px}
.sg-card{background:var(--c-surface);border:1px solid var(--c-border);border-radius:12px;padding:10px 16px;
  border-left:3px solid var(--accent)}
.sg-card.buy{border-left-color:var(--c-up)}.sg-card.sell{border-left-color:var(--c-down)}
.sg-lbl{font-size:12px;font-weight:600;letter-spacing:.04em;text-transform:uppercase;color:var(--c-text-2)}
.sg-val{font-size:24px;font-weight:700;color:var(--c-text);font-variant-numeric:tabular-nums}
.sg-val.buy{color:var(--c-up)}.sg-val.sell{color:var(--c-down)}
.sg-head{display:flex;align-items:center;gap:8px;margin:2px 0 6px;font-weight:700;color:var(--c-text)}
.sg-pill{border-radius:999px;padding:1px 10px;font-size:12px;font-weight:700}
.sg-pill.buy{color:var(--c-up);background:var(--c-up-bg)}.sg-pill.sell{color:var(--c-down);background:var(--c-down-bg)}
</style>"""


def _load_scanner_signals(asset_type):
    try:
        # Obtain a connection using the project's existing utility.
        from database.connection import get_db_connection

        conn = get_db_connection()
        try:
            with conn.cursor() as cur:
                records = fetch_scanner_signals_with_latest_data(cur, asset_type)
            return pd.DataFrame(records)
        finally:
            conn.close()
    except Exception as e:
        log(f"ERROR loading scanner signals: {e}")
        raise


def _side(bias) -> str:
    s = str(bias).strip().lower()
    if any(w in s for w in _BUY_WORDS):
        return "buy"
    if any(w in s for w in _SELL_WORDS):
        return "sell"
    return "other"


def _arrow(v) -> str:
    """Chandelier direction -> arrow. Handles numbers (+1/-1) and text."""
    if v is None or pd.isna(v):
        return "–"
    try:
        return "▲" if float(v) > 0 else "▼" if float(v) < 0 else "–"
    except (TypeError, ValueError):
        s = str(v).lower()
        return "▲" if any(w in s for w in _BUY_WORDS) else "▼" if any(w in s for w in _SELL_WORDS) else str(v)


def _prepare(df: pd.DataFrame) -> pd.DataFrame:
    out = pd.DataFrame({
        "Symbol": df["symbol"],
        "Scanner": df["scanner_name"],
        "Signal date": pd.to_datetime(df["signal_date"]).dt.date,
        "Age (d)": (pd.Timestamp.today().normalize() - pd.to_datetime(df["signal_date"])).dt.days,
        "TF": df["signal_timeframe"],
        "Change %": pd.to_numeric(df["signal_pct_price_change"], errors="coerce"),
        "RSI D": pd.to_numeric(df["daily_rsi_9"], errors="coerce"),
        "RSI W": pd.to_numeric(df["weekly_rsi_9"], errors="coerce"),
        "CE D": df["daily_ce_direction"].map(_arrow),
        "CE W": df["weekly_ce_direction"].map(_arrow),
    })
    return out.sort_values("Signal date", ascending=False)


_COLUMNS = {
    "Signal date": st.column_config.DateColumn("Date", format="DD MMM"),
    "Age (d)": st.column_config.NumberColumn("Age", format="%dd", width="small"),
    "TF": st.column_config.TextColumn("TF", width="small"),
    "Change %": st.column_config.NumberColumn("Change", format="%+.2f%%", width="small"),
    "RSI D": st.column_config.ProgressColumn("RSI D", min_value=0, max_value=100, format="%.0f", width="small"),
    "RSI W": st.column_config.ProgressColumn("RSI W", min_value=0, max_value=100, format="%.0f", width="small"),
    "CE D": st.column_config.TextColumn("CE D", width="small"),
    "CE W": st.column_config.TextColumn("CE W", width="small"),
}


def _board(side: str, title: str, table: pd.DataFrame) -> None:
    st.html(f'<div class="sg-head">{title}<span class="sg-pill {side}">{len(table)}</span></div>')
    if table.empty:
        st.caption("No signals for the current filters.")
        return
    st.dataframe(table, hide_index=True, width="stretch", height=460,
                 column_config=_COLUMNS, key=f"signals_table_{side}")


def handle_signals_operations():
    try:
        st.html(_CSS)

        c1, c2, c3, c4 = st.columns([1.2, 1.6, 1.2, 1.2])
        selected_asset = c1.selectbox("Asset Type", list(ASSET_CHOICE_MAP.keys()), key="signals_asset_type")
        asset_type = ASSET_CHOICE_MAP[selected_asset]

        with st.spinner("Loading scanner signals..."):
            df = _load_scanner_signals(asset_type)

        if df.empty:
            st.info("No scanner signals found.")
            return

        scanners = sorted(df["scanner_name"].dropna().unique())
        timeframes = sorted(df["signal_timeframe"].dropna().unique())
        pick_scanners = c2.multiselect("Scanner", scanners, default=scanners, key="signals_scanners")
        pick_tf = c3.multiselect("Timeframe", timeframes, default=timeframes, key="signals_tf")
        days = c4.slider("Last N days", 1, 180, 180, key="signals_days")

        cutoff = pd.Timestamp.today().normalize() - pd.Timedelta(days=days)
        view = df[
            df["scanner_name"].isin(pick_scanners)
            & df["signal_timeframe"].isin(pick_tf)
            & (pd.to_datetime(df["signal_date"]) >= cutoff)
        ]
        sides = view["scanner_bias"].map(_side)
        buys, sells = _prepare(view[sides == "buy"]), _prepare(view[sides == "sell"])

        total = len(buys) + len(sells)
        net = f"{(len(buys) - len(sells)) / total * 100:+.0f}%" if total else "–"
        today = pd.Timestamp.today().date()
        fresh = int((pd.to_datetime(view["signal_date"]).dt.date == today).sum())
        st.html(
            '<div class="sg-sum">'
            f'<div class="sg-card buy"><div class="sg-lbl">Buy signals</div><div class="sg-val buy">{len(buys)}</div></div>'
            f'<div class="sg-card sell"><div class="sg-lbl">Sell signals</div><div class="sg-val sell">{len(sells)}</div></div>'
            f'<div class="sg-card"><div class="sg-lbl">Net bias</div><div class="sg-val">{net}</div></div>'
            f'<div class="sg-card"><div class="sg-lbl">Today</div><div class="sg-val">{fresh}</div></div>'
            '</div>'
        )

        left, right = st.columns(2, gap="medium")
        with left:
            _board("buy", "Buy", buys)
        with right:
            _board("sell", "Sell", sells)

        other = int((sides == "other").sum())
        if other:
            st.caption(f"{other} signal(s) have a bias that is neither buy nor sell and are only in the full data below.")

        with st.expander("Full data (all columns)"):
            st.dataframe(view, width="stretch", hide_index=True, alt="Stored scanner signals")
            st.download_button("Download CSV", view.to_csv(index=False).encode(), "scanner_signals.csv", "text/csv")

    except Exception as e:
        log(f"Scanner Signals Display Error: {e}")
        st.error(f"Unable to load scanner signals: {e}")