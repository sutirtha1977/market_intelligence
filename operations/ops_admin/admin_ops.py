"""System admin page."""

from collections.abc import Callable

from core.components import view_switch


def _daily() -> None:
    from operations.ops_admin.daily_ops import handle_daily_operations
    handle_daily_operations()


def _yahoo() -> None:
    from operations.ops_admin.yahoo_ops import handle_yahoo_operations
    handle_yahoo_operations()


def _nse() -> None:
    from operations.ops_admin.nse_ops import handle_nse_operations
    handle_nse_operations()


def _database() -> None:
    from operations.ops_admin.database_ops import handle_database_operations
    handle_database_operations()


WORKSPACES: dict[str, Callable[[], None]] = {
    "Yahoo Finance": _yahoo,
    "NSE indices": _nse,
    "Daily run": _daily,
    "Database": _database,
}


def handle_admin_operations() -> None:
    WORKSPACES[view_switch("Workspace", list(WORKSPACES), key="admin_workspace")]()
