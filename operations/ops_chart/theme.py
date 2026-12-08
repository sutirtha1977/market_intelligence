# operations/ops_chart/theme.py
LIGHT = dict(bg="#ffffff", fg="#131722", grid="#e0e3eb", up="#26a69a",
             down="#ef5350", cross="#9598a1", draw="#2962ff",
             border="#e0e3eb", accent="#2962ff", muted="#787b86")
DARK = dict(bg="#131722", fg="#d1d4dc", grid="#2a2e39", up="#26a69a",
            down="#ef5350", cross="#787b86", draw="#5b9cf6",
            border="#2a2e39", accent="#2962ff", muted="#868993")

T = dict(LIGHT)          # live theme (mutated in place)


def set_dark(flag: bool) -> None:
    T.clear()
    T.update(DARK if flag else LIGHT)


def stylesheet() -> str:
    return f"""
    QWidget {{ background:{T['bg']}; color:{T['fg']}; font-size:12px; }}
    QToolBar {{ border:none; spacing:3px; padding:2px; }}
    QToolButton, QPushButton {{ border:none; padding:4px 7px; border-radius:4px; }}
    QToolButton:hover, QPushButton:hover {{ background:{T['grid']}; }}
    QToolButton:checked {{ background:{T['grid']}; color:{T['accent']}; }}
    QToolButton::menu-indicator {{ image:none; }}
    QTreeWidget, QListWidget, QLineEdit, QComboBox {{ border:1px solid {T['border']}; }}
    QHeaderView::section {{ background:{T['bg']}; color:{T['muted']};
                            border:none; padding:3px; }}
    QMenu {{ border:1px solid {T['border']}; }}
    QMenu::item:selected {{ background:{T['grid']}; }}
    QSplitter::handle {{ background:{T['border']}; }}
    QDockWidget {{ border:none; }}
    """
