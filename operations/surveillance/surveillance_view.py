"""Surveillance & Monitoring: the stocks NSE has placed under watch or restriction."""

import csv
import io
from collections import Counter
from datetime import datetime
from html import escape

import streamlit as st

from config.logger import log
from core.components import empty_state, title_html
from operations.common.queries import upcoming_holidays
from services.market import nse_surveillance_service as nse
from services.market.session_service import IST

# Short caches keep the number of requests to NSE low.
_asm = st.cache_data(ttl="15m", show_spinner="Asking NSE...")(nse.get_asm_stocks)
_gsm = st.cache_data(ttl="15m", show_spinner="Asking NSE...")(nse.get_gsm_stocks)


@st.cache_data(ttl="15m", show_spinner="Looking for the latest surveillance file...")
def _short_file(today, holidays):
    return nse.get_short_term_stocks(today, set(holidays))


@st.cache_data(ttl="5m", show_spinner="Looking for the latest F&O ban list...")
def _ban_file(today, holidays):
    return nse.get_fo_ban_stocks(today, set(holidays))


def _dated(cached):
    """A reader that asks `cached` for today's list."""
    def read():
        try:
            holidays = tuple(row["holiday_date"] for row in upcoming_holidays())
        except Exception:
            holidays = ()  # a missing file still moves on to another day
        return cached(datetime.now(IST).date(), holidays)

    read.clear = cached.clear
    return read


_short = _dated(_short_file)
_ban = _dated(_ban_file)

# name, what it means, reader, column holding the stage
LISTS = (
    ("ASM long term", "Additional surveillance", _asm, "Indicator"),
    ("ASM short term", "Additional surveillance", _short, "Stage"),
    ("GSM", "Graded surveillance", _gsm, "Stage"),
    ("F&O ban", "No new F&O positions", _ban, None),
)
NAMES = [name for name, _, _, _ in LISTS]
OVERLAP_SHOWN = 24
ROMAN = {"I": 1, "II": 2, "III": 3, "IV": 4, "V": 5, "VI": 6}


def _read(label: str, read):
    """(rows, None), or (None, why they are missing)."""
    try:
        return read(), None
    except ModuleNotFoundError as exc:
        return None, f"Install it with: pip install -r requirements.txt (missing {exc.name})."
    except Exception as exc:
        log(f"{label} list could not be read: {exc}", "error")
        return None, f"{exc}. Wait a few minutes, then select Refresh."


def level(stage) -> int | None:
    """The number in a stage such as 2, '2' or 'LTASM - IV'."""
    words = str(stage if stage is not None else "").split()
    if not words:
        return None
    last = words[-1].upper()
    return int(last) if last.isdigit() else ROMAN.get(last)


def stage_label(stage) -> str:
    number = level(stage)
    if number is None:
        return str(stage or "—")
    text = str(stage).split()[-1].upper()
    return f"Stage {text}"


def distribution(rows: list[dict], column: str) -> list[tuple[str, int]]:
    """(stage, stocks) pairs, lowest stage first."""
    counts = Counter(stage_label(row[column]) for row in rows)
    order = {stage_label(row[column]): level(row[column]) for row in rows}
    return sorted(counts.items(), key=lambda pair: (order[pair[0]] is None, order[pair[0]] or 0))


def overlaps(results: dict[str, list[dict] | None]) -> list[tuple[str, list[str]]]:
    """Stocks on two or more different lists, those on the most lists first."""
    found: dict[str, list[str]] = {}
    for name, rows in results.items():
        for symbol in {row["Symbol"] for row in rows or [] if row["Symbol"]}:
            found.setdefault(symbol, []).append(name)
    return sorted(
        ((symbol, names) for symbol, names in found.items() if len(names) > 1),
        key=lambda pair: (-len(pair[1]), pair[0]),
    )


def matching(rows: list[dict], query: str) -> list[dict]:
    """Rows whose symbol or company contains the query, ignoring case."""
    needle = query.strip().casefold()
    return [
        row for row in rows
        if needle in f"{row['Symbol'] or ''} {row.get('Company') or ''}".casefold()
    ]


def _card(name: str, meaning: str, column: str | None, rows: list[dict] | None) -> str:
    count = "—" if rows is None else f"{len(rows):,}"
    if rows is None:
        detail = '<p class="quiet">Not available. See the list below.</p>'
    elif not rows:
        detail = '<p class="quiet">No stocks on this list.</p>'
    elif column:
        parts = distribution(rows, column)
        bar = "".join(
            f'<i class="s{min(i, 5)}" style="flex:{n}"></i>' for i, (_, n) in enumerate(parts)
        )
        legend = "".join(
            f'<span><i class="s{min(i, 5)}"></i>{escape(label)}<b>{n:,}</b></span>'
            for i, (label, n) in enumerate(parts)
        )
        detail = f'<div class="bar">{bar}</div><div class="legend">{legend}</div>'
    else:
        chips = "".join(f"<em>{escape(str(row['Symbol']))}</em>" for row in rows[:6])
        more = f"<span>and {len(rows) - 6} more</span>" if len(rows) > 6 else ""
        detail = f'<div class="chips">{chips}{more}</div>'
    return (
        f'<div class="card"><div class="head"><b>{escape(name)}</b><span>{escape(meaning)}</span>'
        f'</div><div class="count">{count}</div>{detail}</div>'
    )


def _overlap_html(found: list[tuple[str, list[str]]]) -> str:
    items = "".join(
        f'<div class="item"><b>{escape(symbol)}</b>'
        + "".join(f"<em>{escape(name)}</em>" for name in names)
        + "</div>"
        for symbol, names in found
    )
    return f'<div class="mi-overlap">{items}</div>'


def _cell(column: str, row: dict) -> str:
    value = row.get(column)
    if column in ("Indicator", "Stage"):
        number = level(value)
        tone = "low" if number is None or number <= 1 else "mid" if number <= 3 else "high"
        return f'<td><span class="badge {tone}">{escape(stage_label(value))}</span></td>'
    if column == "Last price":
        return f'<td class="num">{"—" if value is None else f"{value:,.2f}"}</td>'
    if column == "Change %":
        if value is None:
            return '<td class="num">—</td>'
        tone = "up" if value > 0 else "down" if value < 0 else ""
        return f'<td class="num {tone}">{value:+.2f}%</td>'
    return f"<td>{escape(str(value or '—'))}</td>"


def table_html(rows: list[dict], stage_column: str | None) -> str:
    """The list, highest stage first, with the company under its symbol."""
    if stage_column:
        rows = sorted(rows, key=lambda r: (-(level(r[stage_column]) or -1), r["Symbol"] or ""))
    columns = [c for c in rows[0] if c not in ("Symbol", "Company")]
    head = "".join(
        f'<th class="num">{escape(c)}</th>' if c in ("Last price", "Change %")
        else f"<th>{'Stage' if c == 'Indicator' else escape(c)}</th>"
        for c in columns
    )
    body = ""
    for row in rows:
        company = row.get("Company")
        under = f"<small>{escape(str(company))}</small>" if company else ""
        body += (
            f'<tr><th><b>{escape(str(row["Symbol"] or "—"))}</b>{under}</th>'
            + "".join(_cell(c, row) for c in columns)
            + "</tr>"
        )
    return (
        f'<div class="mi-table framed text"><table><thead><tr><th>Stock</th>{head}</tr></thead>'
        f"<tbody>{body}</tbody></table></div>"
    )


def as_csv(rows: list[dict]) -> str:
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)
    return buffer.getvalue()


def _lists(results) -> None:
    with st.container(horizontal=True, horizontal_alignment="distribute",
                      vertical_alignment="bottom"):
        chosen = st.segmented_control(
            "List", NAMES, default=NAMES[0], key="surveillance_list",
            label_visibility="collapsed",
        ) or NAMES[0]
        query = st.text_input(
            "Find a stock", placeholder="Find a symbol or company",
            key="surveillance_query", label_visibility="collapsed", width=300,
        ).strip()

    if query:
        found = [name for name, (rows, _) in results.items() if rows and matching(rows, query)]
        note = f"Matches in: {', '.join(found)}." if found else "No match on the lists shown."
        if any(rows is None for rows, _ in results.values()):
            note += " Some lists could not be read."
        st.caption(note)

    rows, problem = results[chosen]
    column = next(c for name, _, _, c in LISTS if name == chosen)
    if rows is None:
        empty_state(f"{chosen} list is not available", problem, "cloud_off")
        return
    shown = matching(rows, query) if query else rows
    if not shown:
        if rows:
            empty_state("No match", f"Nothing on this list matches “{query}”.")
        else:
            empty_state("The list is empty", "NSE returned no stocks.", "check_circle")
        return
    st.html(table_html(shown, column))
    with st.container(horizontal=True, horizontal_alignment="distribute",
                      vertical_alignment="center"):
        st.caption(f"{len(shown):,} of {len(rows):,} stocks")
        st.download_button(
            "Download CSV", as_csv(shown), f"{chosen.lower().replace(' ', '_')}.csv",
            "text/csv", icon=":material/download:", type="tertiary",
        )


def handle_surveillance_operations() -> None:
    with st.container(horizontal=True, horizontal_alignment="right"):
        if st.button("Refresh", icon=":material/refresh:"):
            for _, _, read, _ in LISTS:
                read.clear()

    results = {name: _read(name, read) for name, _, read, _ in LISTS}
    rows_by_list = {name: rows for name, (rows, _) in results.items()}

    cards = "".join(
        _card(name, meaning, column, rows_by_list[name]) for name, meaning, _, column in LISTS
    )
    st.html(f'<div class="mi-watch">{cards}</div>')

    found = overlaps(rows_by_list)
    if found:
        with st.container(key="panel_surveillance_overlap"):
            note = f"{len(found):,} stocks"
            if len(found) > OVERLAP_SHOWN:
                note += f", first {OVERLAP_SHOWN} shown"
            st.html(title_html("On more than one list", note))
            st.html(_overlap_html(found[:OVERLAP_SHOWN]))

    with st.container(key="panel_surveillance_lists"):
        _lists(results)
