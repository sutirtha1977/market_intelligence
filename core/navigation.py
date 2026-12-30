"""Page registry and sidebar navigation."""

from collections.abc import Callable
from dataclasses import dataclass

import streamlit as st

from core.components import Tick, apply_theme, page_header
from services.market.session_service import MarketSession

SessionSource = Callable[[], MarketSession]
TapeSource = Callable[[], list[Tick]]


@dataclass(frozen=True)
class AppPage:
    """One navigation entry. `key` is also the URL path."""

    key: str
    label: str
    icon: str
    subtitle: str
    render: Callable[[], None]
    tape: bool = True  # False where the page already shows these figures


def _as_page(
    entry: AppPage, default: bool, get_session: SessionSource, get_tape: TapeSource
) -> st.Page:
    def view() -> None:
        apply_theme()
        page_header(entry.label, entry.subtitle, get_session, get_tape if entry.tape else None)
        entry.render()

    return st.Page(
        view,
        title=entry.label,
        icon=f":material/{entry.icon}:",
        url_path=entry.key,
        default=default,
    )


def run_navigation(
    groups: dict[str, tuple[AppPage, ...]],
    get_session: SessionSource,
    get_tape: TapeSource,
) -> None:
    """Build the grouped sidebar and run the selected page."""
    first = next(iter(groups.values()))[0]
    st.navigation(
        {
            group: [_as_page(entry, entry is first, get_session, get_tape) for entry in entries]
            for group, entries in groups.items()
        },
        expanded=True,
    ).run()
