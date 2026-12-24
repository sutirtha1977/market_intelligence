"""Scanners page."""

from core.components import view_switch
from operations.common.scan_page import render_scan
from services.scanners.registry import SCANNERS


def handle_scanner_operations() -> None:
    title = view_switch("Scanner", [scan.title for scan in SCANNERS], key="scanner_choice")
    render_scan(next(scan for scan in SCANNERS if scan.title == title))
