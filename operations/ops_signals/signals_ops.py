"""Daily Signals: where every stored signal stands against the latest daily close."""

from html import escape
from urllib.parse import quote

import pandas as pd
import streamlit as st

from config.db_config import ASSET_CHOICE_MAP
from core.components import (
    Stat,
    empty_state,
    format_price,
    section_title,
    signed_tone,
    stat_strip,
)
from core.tokens import active_palette, mix
from operations.common.queries import scanner_signals, to_csv
from services.scanners.registry import scanner_title
from services.signals.signal_metrics import ABOVE, BELOW, NO_DATA, WITHIN, ZONES

ALL_MARKETS = "All markets"
PERIODS = {"30 days": 30, "60 days": 60, "90 days": 90, "180 days": 180,
           "365 days": 365, "All": None}
DEFAULT_PERIOD = "90 days"
SIDES = ("Buy", "Sell")
TABLE_HEIGHT = 600

_PRICE = st.column_config.NumberColumn
_COLUMNS = {
    "Symbol": st.column_config.TextColumn(pinned=True, width=108),
    "Scanner": st.column_config.TextColumn(width=112),
    "Date": st.column_config.DateColumn(format="DD MMM YY", width=84),
    "Age": _PRICE(format="%dd", width=48),
    "Close": _PRICE("Latest close", width=92),
    "Range": st.column_config.TextColumn(width=68, help="Latest close against the signal bar"),
    "Beyond": _PRICE(
        "Beyond range", width=96,
        help="Above the signal high (+) or below the signal low (−). 0 is inside the range.",
    ),
    "Position": st.column_config.ImageColumn(
        width=200, help="Marks at signal low and high, and 5% and 10% beyond them",
    ),
    "SMA 20": st.column_config.TextColumn(width=68, help="Latest close against daily SMA 20"),
    "SMA 50": st.column_config.TextColumn(width=68, help="Latest close against daily SMA 50"),
    "Since": _PRICE("Since signal", width=92, help="Latest close against the signal close"),
    "High": _PRICE("Signal high", width=88), "Low": _PRICE("Signal low", width=88),
    "+5%": _PRICE("High +5%", width=80), "+10%": _PRICE("High +10%", width=84),
    "−5%": _PRICE("Low −5%", width=80), "−10%": _PRICE("Low −10%", width=84),
    "Bar": st.column_config.TextColumn(width=44, help="Timeframe of the signal bar"),
    "Change": _PRICE("Signal bar change", width=110),
    "RSI D": st.column_config.ProgressColumn(
        "RSI 9 daily", min_value=0, max_value=100, format="%.0f", width=90),
    "RSI W": st.column_config.ProgressColumn(
        "RSI 9 weekly", min_value=0, max_value=100, format="%.0f", width=90),
    "Price date": st.column_config.DateColumn(format="DD MMM YY", width=88),
}


# ------------------------------------------------------------------ visuals

def _tones(side: str) -> tuple[str, str]:
    """Palette names for (above the range, below the range) on this side."""
    return ("up", "down") if side == "Buy" else ("down", "up")


def position_image(row: pd.Series, palette: dict[str, str]) -> str:
    """A small ruler: 10%, 5% and the signal range, with the latest close marked."""
    if row["range_status"] == NO_DATA:
        return ""
    above, below = _tones(row["scanner_bias"])
    step, band, width = 25, 30, 180
    inside_from, inside_to = step * 3, step * 3 + band
    if row["range_status"] == WITHIN:
        span = row["signal_high"] - row["signal_low"]
        share = (row["daily_close"] - row["signal_low"]) / span if span > 0 else 0.5
        x = inside_from + share * band
    else:
        steps = min(abs(row["distance_pct"]) / 5, 3)
        x = inside_to + steps * step if row["range_status"] == ABOVE else inside_from - steps * step
    x = min(max(x, 5), width - 5)
    blocks = [(inside_from, band, mix(palette["muted"], palette["surface"], 0.35))]
    for number, strength in enumerate((0.18, 0.32, 0.48)):
        blocks.append((inside_to + number * step, step - 1,
                       mix(palette[above], palette["surface"], strength)))
        blocks.append((inside_from - (number + 1) * step, step - 1,
                       mix(palette[below], palette["surface"], strength)))
    rects = "".join(
        f'<rect x="{left}" y="12" width="{size}" height="8" fill="{fill}"/>'
        for left, size, fill in blocks
    )
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="32">{rects}'
        f'<circle cx="{x:.1f}" cy="16" r="5" fill="{palette["text"]}" '
        f'stroke="{palette["surface"]}" stroke-width="1.5"/></svg>'
    )
    return "data:image/svg+xml;utf8," + quote(svg)


def scanner_cards(signals: pd.DataFrame) -> str:
    """One card per market, scanner and bias, with the spread of positions."""
    palette = active_palette()
    cards = []
    groups = signals.groupby(["market", "scanner_name", "scanner_bias"], sort=True)
    for (market, scanner, side), rows in groups:
        above, below = (palette[tone] for tone in _tones(side))
        total = len(rows)
        counts = rows["range_status"].value_counts()
        parts = [(ABOVE, above), (WITHIN, mix(palette["muted"], palette["surface"], 0.45)),
                 (BELOW, below), (NO_DATA, palette["surface-alt"])]
        bar = "".join(
            f'<i style="flex:{counts[name]};background:{color}" '
            f'title="{name}: {counts[name]}"></i>'
            for name, color in parts if counts.get(name)
        )
        legend = " · ".join(
            f"{counts.get(name, 0) / total:.0%} {name.lower()}" for name in (ABOVE, WITHIN, BELOW)
        )
        trend = (rows["sma20_side"] == ABOVE).mean()
        cards.append(
            f'<div class="mi-scan"><div class="head"><b>{escape(scanner_title(scanner))}</b>'
            f'<span class="badge {side.lower()}">{side.upper()}</span></div>'
            f'<div class="sub">{escape(market)}</div>'
            f'<div class="count">{total:,}<small> signals</small></div>'
            f'<div class="bar">{bar}</div><div class="legend">{legend}</div>'
            f'<div class="legend">{trend:.0%} above SMA 20</div></div>'
        )
    return f'<div class="mi-scans">{"".join(cards)}</div>'


def detail_html(row: pd.Series) -> str:
    """The selected signal as a price ladder, highest level first."""
    side, status = row["scanner_bias"], row["range_status"]
    head = (
        f'<div class="head"><b>{escape(str(row["symbol"]))}</b>'
        f'<span class="badge {side.lower()}">{side.upper()}</span></div>'
        f'<div class="sub">{escape(scanner_title(row["scanner_name"]))}, '
        f'{escape(row["signal_timeframe"])} bar of {row["signal_date"]:%d %b %Y}</div>'
    )
    if status == NO_DATA:
        return f'<div class="mi-signal">{head}<p>No daily price or signal range stored.</p></div>'

    tone = {"With signal": "up", "Against signal": "down"}.get(row["outcome"], "")
    if status == ABOVE:
        verdict = f"{row['distance_pct']:.2f}% above the signal high"
    elif status == BELOW:
        verdict = f"{-row['distance_pct']:.2f}% below the signal low"
    else:
        verdict = "Inside the signal range"
    close = float(row["daily_close"])
    levels = [("High +10%", row["high_10"]), ("High +5%", row["high_5"]),
              ("Signal high", row["signal_high"]), ("Signal low", row["signal_low"]),
              ("Low −5%", row["low_5"]), ("Low −10%", row["low_10"])]
    ladder = [(label, float(price), False) for label, price in levels]
    ladder.append(("Latest close", close, True))
    ladder.sort(key=lambda item: (-item[1], not item[2]))
    lines = "".join(
        f'<div class="rung{" now" if now else ""}"><span>{label}</span>'
        f"<b>{format_price(price)}</b>"
        f"<em>{'' if now else f'{(close / price - 1) * 100:+.1f}%'}</em></div>"
        for label, price, now in ladder
    )
    chips = "".join(
        f'<span class="chip {"up" if row[column] == ABOVE else "down"}">'
        f"{row[column]} {label}</span>"
        for column, label in (("sma20_side", "SMA 20"), ("sma50_side", "SMA 50"))
        if row[column] != NO_DATA
    )
    return (
        f'<div class="mi-signal">{head}'
        f'<div class="verdict {tone}">{escape(verdict)}<small>{row["outcome"]}</small></div>'
        f'<div class="ladder">{lines}</div><div class="chips">{chips}</div>'
        f'<div class="sub">Percentages are the close against each level. '
        f'Close of {row["daily_date"]:%d %b %Y}.</div></div>'
    )


# ------------------------------------------------------------------- table

def board_table(signals: pd.DataFrame, today: pd.Timestamp) -> pd.DataFrame:
    """The columns shown in the table, in reading order."""
    dates = pd.to_datetime(signals["signal_date"])
    table = pd.DataFrame({
        "Symbol": signals["symbol"],
        "Scanner": signals["scanner_name"].map(scanner_title),
        "Date": dates.dt.date,
        "Age": (today - dates).dt.days,
        "Close": signals["daily_close"],
        "Range": signals["range_status"],
        "Beyond": signals["distance_pct"],
        "Position": "",
        "SMA 20": signals["sma20_side"],
        "SMA 50": signals["sma50_side"],
        "Since": signals["since_pct"],
        "High": signals["signal_high"], "Low": signals["signal_low"],
        "+5%": signals["high_5"], "+10%": signals["high_10"],
        "−5%": signals["low_5"], "−10%": signals["low_10"],
        "Bar": signals["signal_timeframe"],
        "Change": signals["signal_pct_price_change"].astype(float),
        "RSI D": signals["daily_rsi_9"].astype(float),
        "RSI W": signals["weekly_rsi_9"].astype(float),
        "Price date": pd.to_datetime(signals["daily_date"]).dt.date,
    })
    if signals["market"].nunique() > 1:
        table.insert(1, "Market", signals["market"])
    return table


def _styled(table: pd.DataFrame, side: str):
    palette = active_palette()
    above, below = _tones(side)

    def chip(tone: str) -> str:
        return f"color:{palette[tone]};background-color:{palette[tone + '-soft']};font-weight:600"

    def status(value: str) -> str:
        return {ABOVE: chip(above), BELOW: chip(below)}.get(value, "")

    def beyond(value: float) -> str:
        if pd.isna(value) or value == 0:
            return ""
        return f"color:{palette[above if value > 0 else below]};font-weight:600"

    def trend(value: str) -> str:
        return {ABOVE: f"color:{palette['up']}", BELOW: f"color:{palette['down']}"}.get(value, "")

    # Long periods can exceed the default limit on styled cells.
    if table.size > pd.get_option("styler.render.max_elements"):
        pd.set_option("styler.render.max_elements", table.size)
    return (
        table.style.map(status, subset=["Range"]).map(beyond, subset=["Beyond"])
        .map(trend, subset=["SMA 20", "SMA 50"])
        .format(format_price, subset=["Close", "High", "Low", "+5%", "+10%", "−5%", "−10%"])
        .format("{:+.2f}%", subset=["Beyond", "Since", "Change"], na_rep="—")
    )


def _board(view: pd.DataFrame, side: str, today: pd.Timestamp, signature: str) -> None:
    rows = view[view["scanner_bias"] == side].reset_index(drop=True)
    listing, detail = st.columns([3, 1.15], gap="medium")
    with listing, st.container(key="panel_signal_table"):
        section_title(f"{side} signals", f"{len(rows):,} matching. Select a row for its levels.")
        if rows.empty:
            st.caption("No signals match these filters.")
            return
        table = board_table(rows, today)
        palette = active_palette()
        table["Position"] = [position_image(row, palette) for _, row in rows.iterrows()]
        selection = st.dataframe(
            _styled(table, side), hide_index=True, height=TABLE_HEIGHT, row_height=36,
            column_config=_COLUMNS, on_select="rerun", selection_mode="single-row-required",
            selection_default={"selection": {"rows": [0]}},
            # New filters give a new table, so a row number never points at another signal.
            key=f"signals_{side}_{signature}", alt=f"{side} signals",
        )
    chosen = selection.selection.rows
    with detail, st.container(key="panel_signal_detail"):
        st.html(detail_html(rows.iloc[chosen[0] if chosen and chosen[0] < len(rows) else 0]))


# -------------------------------------------------------------------- page

def _load(market: str) -> pd.DataFrame:
    markets = ASSET_CHOICE_MAP if market == ALL_MARKETS else {market: ASSET_CHOICE_MAP[market]}
    frames = [scanner_signals(key).assign(market=label) for label, key in markets.items()]
    filled = [frame for frame in frames if not frame.empty]
    return pd.concat(filled, ignore_index=True) if filled else frames[0]


def filter_signals(
    signals: pd.DataFrame, today: pd.Timestamp, days: int | None,
    scanners: list[str] = (), frames: list[str] = (),
) -> pd.DataFrame:
    """Apply the period, scanner and bar filters. Empty filters mean everything."""
    keep = pd.Series(True, index=signals.index)
    if days:
        keep &= pd.to_datetime(signals["signal_date"]) >= today - pd.Timedelta(days=days)
    if scanners:
        keep &= signals["scanner_name"].isin(scanners)
    if frames:
        keep &= signals["signal_timeframe"].isin(frames)
    return signals[keep]


def _overview(view: pd.DataFrame) -> None:
    buys, sells = view[view["scanner_bias"] == "Buy"], view[view["scanner_bias"] == "Sell"]
    total = len(buys) + len(sells)
    net = (len(buys) - len(sells)) / total * 100 if total else 0.0
    priced = view[view["outcome"] != NO_DATA]
    share = (priced["outcome"] == "With signal").mean() * 100 if len(priced) else None
    newest = view["signal_date"].max() if len(view) else None
    stat_strip([
        Stat("Buy signals", f"{len(buys):,}", f"{buys['symbol'].nunique()} symbols", tone="up"),
        Stat("Sell signals", f"{len(sells):,}", f"{sells['symbol'].nunique()} symbols", tone="down"),
        Stat("Net bias", "—" if not total else f"{net:+.0f}%" if net else "0%",
             "buys minus sells, as a share of all", tone=signed_tone(net)),
        Stat("Moved with the signal", "—" if share is None else f"{share:.0f}%",
             "buys above high, sells below low"),
        Stat("Newest signal", f"{newest:%d %b %Y}" if newest else "—",
             f"{int((view['signal_date'] == newest).sum())} on that date" if newest else ""),
    ])


def handle_signals_operations() -> None:
    with st.container(key="panel_signal_filters"):
        market_col, period_col = st.columns([1, 2.4], gap="medium")
        market = market_col.selectbox(
            "Market", [*ASSET_CHOICE_MAP, ALL_MARKETS], key="signals_asset")
        days = PERIODS[period_col.segmented_control(
            "Signals from the last", list(PERIODS), default=DEFAULT_PERIOD, required=True,
            key="signals_period")]
        try:
            signals = _load(market)
        except Exception as exc:
            st.error(f"Signals could not be read. {exc}")
            return
        scanner_col, frame_col, search_col = st.columns([2, 1.2, 1.4], gap="medium")
        scanners = scanner_col.multiselect(
            "Scanner", sorted(signals["scanner_name"].unique()), format_func=scanner_title,
            placeholder="All scanners", key=f"signals_scanners_{market}")
        frames = frame_col.multiselect(
            "Bar", sorted(signals["signal_timeframe"].unique()),
            placeholder="All bars", key=f"signals_frames_{market}")
        query = search_col.text_input("Symbol", placeholder="Find a symbol", key="signals_search")

    if signals.empty:
        empty_state(
            "No stored signals for this market",
            "Run a scan on the Scanners page. Its signals are stored and shown here.",
            "notifications",
        )
        return

    today = pd.Timestamp.today().normalize()
    view = filter_signals(signals, today, days, scanners, frames)
    if query.strip():
        view = view[view["symbol"].str.contains(query.strip(), case=False, regex=False)]
    if view.empty:
        empty_state("No signals match these filters", "Choose a longer period or clear a filter.")
        return

    _overview(view)
    st.html(scanner_cards(view))

    counts = view["scanner_bias"].value_counts()
    side_col, zone_col, sma20_col, sma50_col = st.columns(
        [1.2, 2.4, 1, 1], gap="medium", vertical_alignment="bottom")
    side = side_col.segmented_control(
        "Bias", SIDES, default="Buy", required=True, key="signals_side",
        format_func=lambda name: f"{name} ({counts.get(name, 0):,})")
    zones = zone_col.multiselect(
        "Position", list(ZONES), placeholder="Any position", key="signals_zones")
    sma = {
        length: column.segmented_control(
            f"Daily SMA {length}", [ABOVE, BELOW], key=f"signals_sma{length}")
        for length, column in ((20, sma20_col), (50, sma50_col))
    }
    shown = view
    if zones:
        shown = shown[shown["zone"].isin(zones)]
    for length, choice in sma.items():
        if choice:
            shown = shown[shown[f"sma{length}_side"] == choice]

    signature = str(abs(hash((market, days, tuple(scanners), tuple(frames), query,
                              tuple(zones), *sma.values()))))
    _board(shown, side, today, signature)

    latest = view.groupby("market")["daily_date"].transform("max")
    behind = view.loc[view["daily_date"].isna() | (view["daily_date"] < latest), "symbol"].nunique()
    note = (
        "Range colours follow the signal: green moved with it, red against it. "
        "SMA colours show the close above (green) or below (red) the average."
    )
    if behind:
        note += f" {behind} symbols have no bar on their market's latest date; see Price date."
    st.caption(note)

    with st.expander("All columns and CSV download", icon=":material/table:"):
        st.dataframe(shown, hide_index=True, alt="Stored scanner signals, all columns")
        st.download_button(
            "Download CSV", lambda: to_csv(shown), "scanner_signals.csv", "text/csv",
            icon=":material/download:", on_click="ignore",
        )
