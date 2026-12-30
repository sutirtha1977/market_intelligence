"""Latest stored closes for the header tape. Reads the Market View snapshot."""

from core.components import Tick, format_price
from operations.common.queries import today_snapshot

# Snapshot group and label, in tape order.
TAPE = (
    ("india", "Nifty 50"), ("india", "Nifty Bank"), ("india", "India VIX"),
    ("forex", "USD/INR"), ("commodities", "Brent Crude"), ("commodities", "Gold"),
    ("global", "S&P 500"), ("crypto", "Bitcoin"),
)


def tape_ticks(snapshot: dict) -> list[Tick]:
    """Instruments that have a stored price. VIX is a gauge, so it is not toned."""
    ticks = []
    for group, label in TAPE:
        quote = next((q for q in snapshot.get(group) or [] if q["label"] == label), None)
        if not quote or quote["close"] is None:
            continue
        ticks.append(Tick(
            label, format_price(quote["close"], 2), quote["pct"],
            toned=label != "India VIX", detail=f"Close of {quote['date']:%d %b %Y}",
        ))
    return ticks


def market_tape() -> list[Tick]:
    """The tape, or nothing when the database cannot be read: the page still opens."""
    try:
        return tape_ticks(today_snapshot())
    except Exception:
        return []  # the page below reports the database problem
