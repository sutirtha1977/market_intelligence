"""Breadth, movers, most active and 52-week lists, read through `financeindia`.

These calls pass NSE's JSON through unchanged, so each reply is shaped here and
its structure is written to the log. A reply that cannot be read raises.
"""

from typing import Any

from config.logger import log

# The client is shared with Market Status, so NSE's cookies are reused.
from services.market import nse_status_service as nse

UNFAMILIAR = "NSE sent a reply this page does not recognise"


def describe(answer: Any, depth: int = 0) -> str:
    """The structure of a reply: its keys and the fields of one row, without values."""
    if isinstance(answer, dict):
        if depth > 1:
            return "{" + ", ".join(map(str, list(answer)[:30])) + "}"
        inner = (f"{k}: {describe(v, depth + 1)}" for k, v in list(answer.items())[:12])
        return "{" + ", ".join(inner) + "}"
    if isinstance(answer, list):
        first = describe(answer[0], 2) if answer else ""
        return f"[{len(answer)} x {first}]"
    return type(answer).__name__


def _ask(name: str, *args) -> Any:
    answer = getattr(nse._client(), name)(*args)
    log(f"{name}{args} replied {describe(answer)[:600]}")
    return answer


def _pick(item: dict, *names: str) -> Any:
    return next((item[n] for n in names if item.get(n) not in (None, "", "-")), None)


def stock_rows(items: Any) -> list[dict[str, Any]]:
    """Rows with a symbol, under whichever field names this NSE list uses."""
    if not isinstance(items, list):
        raise ValueError(UNFAMILIAR)
    rows = []
    for item in items:
        if not isinstance(item, dict) or not item.get("symbol"):
            continue
        number = {
            "price": ("ltp", "lastPrice"),
            "change": ("perChange", "pChange"),
            "volume": ("totalTradedVolume", "quantityTraded", "tradedQuantity", "trade_quantity"),
            "value": ("totalTradedValue",),
        }
        rows.append({"symbol": str(item["symbol"]),
                     **{key: nse._number(_pick(item, *names)) for key, names in number.items()}})
    if items and not rows:
        raise ValueError(UNFAMILIAR)
    return rows


def variation_groups(answer: Any) -> dict[str, list[dict[str, Any]]]:
    """Gainers or losers by group: NSE sends one `data` list per group."""
    if not isinstance(answer, dict):
        return {"allSec": stock_rows(answer)}
    if isinstance(answer.get("data"), list):
        return {"allSec": stock_rows(answer["data"])}
    groups = {
        name: stock_rows(value["data"])
        for name, value in answer.items()
        if isinstance(value, dict) and isinstance(value.get("data"), list)
    }
    if not groups:
        raise ValueError(UNFAMILIAR)
    return groups


def get_top_gainers() -> dict[str, list[dict[str, Any]]]:
    return variation_groups(_ask("get_top_gainers"))


def get_top_losers() -> dict[str, list[dict[str, Any]]]:
    return variation_groups(_ask("get_top_losers"))


def get_most_active(by: str) -> list[dict[str, Any]]:
    """`by` is 'volume' or 'value'."""
    answer = _ask("get_most_active", by)
    return stock_rows(answer.get("data") if isinstance(answer, dict) else answer)


def get_52week(kind: str) -> list[dict[str, Any]]:
    """Stocks at a new 52-week 'high' or 'low'."""
    answer = _ask("get_52week_high_low", kind)
    return stock_rows(answer.get("data") if isinstance(answer, dict) else answer)


def breadth_rows(answer: Any) -> list[dict[str, Any]]:
    """Advance and decline counts, per index where NSE gives them. Empty if none."""
    def counts(name: str, item: Any) -> dict[str, Any] | None:
        if not isinstance(item, dict):
            return None
        figures = [nse._number(_pick(item, *names)) for names in
                   (("advances", "advance"), ("declines", "decline"), ("unchanged",))]
        if figures[0] is None or figures[1] is None:
            return None
        return {"name": name, "advances": int(figures[0]), "declines": int(figures[1]),
                "unchanged": int(figures[2] or 0)}

    if not isinstance(answer, dict):
        answer = {"data": answer}
    listed = answer.get("data")
    rows = [
        row for item in (listed if isinstance(listed, list) else [])
        if isinstance(item, dict)
        and (row := counts(str(_pick(item, "index", "indexSymbol", "symbol") or ""), item))
        and row["name"]
    ]
    if rows:
        return rows
    total = counts("All", answer.get("advance")) or counts("All", answer)
    return [total] if total else []


def get_breadth() -> list[dict[str, Any]]:
    """From `get_advances_declines`, or NSE's index list if that reply has no counts."""
    try:
        rows = breadth_rows(_ask("get_advances_declines"))
    except Exception as exc:
        log(f"Advances and declines could not be read: {exc}", "warning")
        rows = []
    rows = rows or breadth_rows(_ask("get_all_indices"))
    if not rows:
        raise ValueError(UNFAMILIAR)
    return rows
