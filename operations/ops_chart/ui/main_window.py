# operations/ops_chart/ui/main_window.py
import json
from typing import cast

from pyqtgraph.Qt import QtCore, QtGui, QtWidgets

from operations.ops_chart import theme
from operations.ops_chart import repo
from operations.ops_chart.ui.chart_panel import ChartPanel
from operations.ops_chart.ui.search_dialog import SymbolSearchDialog
from operations.ops_chart.ui.watchlist import WatchlistPanel

LAYOUTS = ["Single", "2 Horizontal", "2 Vertical", "4 Grid"]
LAYOUT_COUNT = {"Single": 1, "2 Horizontal": 2, "2 Vertical": 2, "4 Grid": 4}
TOOLS = [("✛", "Cursor (Esc)", None), ("╱", "Trend line", "trend"),
         ("━", "Horizontal line", "hline"), ("▭", "Rectangle", "rect"),
         ("Fib", "Fib retracement", "fib")]


class MainWindow(QtWidgets.QMainWindow):

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Market Analytics · Charts")
        self.resize(1700, 950)
        self.qs = QtCore.QSettings("MarketIntelligence", "TVApp")
        theme.set_dark(bool(self.qs.value("dark", False, type=bool)))

        # four reusable chart panels: weekly + daily like your TradingView layout
        self.panels = [ChartPanel("W"), ChartPanel("D"), ChartPanel("M"), ChartPanel("D")]
        for p in self.panels:
            p.activated.connect(self._set_active)
            p.symbolRequested.connect(self._search_for)
            p.toolDone.connect(self._tool_done)
        self.active = self.panels[1]
        layout_mode = self.qs.value("layout", "2 Horizontal")
        self.layout_mode = layout_mode if isinstance(layout_mode, str) else "2 Horizontal"
        self.link = bool(self.qs.value("link", True, type=bool))

        self._build_toolbars()
        self._build_watchlist()
        app = cast(QtWidgets.QApplication | None, QtWidgets.QApplication.instance())
        if app is not None:
            app.setStyleSheet(theme.stylesheet())
        self._apply_layout(self.layout_mode)
        QtCore.QTimer.singleShot(0, self._startup)

    # ------------------------------------------------------------- toolbars
    def _build_toolbars(self):
        left = QtWidgets.QToolBar("Drawing tools")
        left.setOrientation(QtCore.Qt.Orientation.Vertical)
        left.setMovable(False)
        self.addToolBar(QtCore.Qt.ToolBarArea.LeftToolBarArea, left)
        grp = QtGui.QActionGroup(self)
        self.tool_actions = {}
        for label, tip, tool in TOOLS:
            a = QtGui.QAction(label, self)
            a.setToolTip(tip)
            a.setCheckable(True)
            a.setActionGroup(grp)
            a.triggered.connect(lambda _=False, t=tool: self._set_tool(t))
            left.addAction(a)
            self.tool_actions[tool] = a
        self.tool_actions[None].setChecked(True)
        left.addSeparator()
        mag = QtGui.QAction("🧲", self)
        mag.setToolTip("Magnet (snap to OHLC)")
        mag.setCheckable(True)
        mag.toggled.connect(lambda f: [setattr(p, "magnet", f) for p in self.panels])
        left.addAction(mag)
        undo = QtGui.QAction("⌫", self)
        undo.setToolTip("Remove last drawing (Ctrl+Z)")
        undo.setShortcut("Ctrl+Z")
        undo.triggered.connect(lambda: self.active.delete_last_drawing())
        left.addAction(undo)
        clear = QtGui.QAction("🗑", self)
        clear.setToolTip("Remove all drawings on this symbol")
        clear.triggered.connect(self._clear_drawings)
        left.addAction(clear)

        esc = QtGui.QAction(self)
        esc.setShortcut("Esc")
        esc.triggered.connect(self._tool_done)
        self.addAction(esc)

        top = QtWidgets.QToolBar("Main")
        top.setMovable(False)
        self.addToolBar(QtCore.Qt.ToolBarArea.TopToolBarArea, top)
        search = QtGui.QAction("🔍 Symbol", self)
        search.setShortcut("Ctrl+K")
        search.triggered.connect(lambda: self._search_for(self.active))
        top.addAction(search)
        top.addSeparator()
        top.addWidget(QtWidgets.QLabel(" Layout "))
        self.layout_combo = QtWidgets.QComboBox()
        self.layout_combo.addItems(LAYOUTS)
        self.layout_combo.setCurrentText(self.layout_mode)
        self.layout_combo.currentTextChanged.connect(self._apply_layout)
        top.addWidget(self.layout_combo)
        self.link_cb = QtWidgets.QCheckBox("Link symbols")
        self.link_cb.setChecked(self.link)
        self.link_cb.toggled.connect(lambda f: setattr(self, "link", f))
        top.addWidget(self.link_cb)
        top.addSeparator()
        dark = QtGui.QAction("🌙 Dark", self)
        dark.setCheckable(True)
        dark.setChecked(bool(self.qs.value("dark", False, type=bool)))
        dark.toggled.connect(self._toggle_dark)
        top.addAction(dark)

    def _build_watchlist(self):
        self.watch = WatchlistPanel()
        self.watch.symbolActivated.connect(self._on_watch_symbol)
        self.dock = QtWidgets.QDockWidget("Watchlist", self)
        self.dock.setWidget(self.watch)
        self.dock.setFeatures(
            QtWidgets.QDockWidget.DockWidgetFeature.DockWidgetClosable)
        self.addDockWidget(
            QtCore.Qt.DockWidgetArea.RightDockWidgetArea, self.dock)
        self.dock.setMinimumWidth(280)
        self.menuBar().addAction(self.dock.toggleViewAction())

    # --------------------------------------------------------------- layout
    def _apply_layout(self, mode):
        mode = cast(str, mode)
        self.layout_mode = mode
        for p in self.panels:
            p.setParent(None)
        P = self.panels

        def split(orient, *ws):
            s = QtWidgets.QSplitter(orient)
            for w in ws:
                s.addWidget(w)
            s.setSizes([1000] * len(ws))
            return s

        H, V = QtCore.Qt.Orientation.Horizontal, QtCore.Qt.Orientation.Vertical
        if mode == "Single":
            root = P[0]
        elif mode == "2 Horizontal":
            root = split(H, P[0], P[1])
        elif mode == "2 Vertical":
            root = split(V, P[0], P[1])
        else:
            root = split(V, split(H, P[0], P[1]), split(H, P[2], P[3]))
        self.setCentralWidget(root)
        self.visible = P[:LAYOUT_COUNT[mode]]
        for p in self.visible:
            p.show()
        if self.active not in self.visible:
            self._set_active(self.visible[-1])
        self._fill_empty()

    def _fill_empty(self):
        src = self.active if self.active.sid else next((p for p in self.visible if p.sid), None)
        if not src:
            return
        for p in self.visible:
            if p.sid is None:
                p.set_symbol(src.prefix, src.sid, src.symbol, src.name, src.exchange)

    # ---------------------------------------------------------------- state
    def _set_active(self, panel):
        self.active = panel
        for p in self.panels:
            p.setActive(p is panel)

    def _set_tool(self, tool):
        for p in self.panels:
            p.set_tool(tool)

    def _tool_done(self):
        self.tool_actions[None].setChecked(True)
        self._set_tool(None)

    def _clear_drawings(self):
        if self.active.sid is None:
            return
        if QtWidgets.QMessageBox.question(
                self, "Remove drawings",
                f"Remove all drawings on {self.active.symbol}?"
        ) == QtWidgets.QMessageBox.StandardButton.Yes:
            for p in self.visible:
                if (p.prefix, p.sid) == (self.active.prefix, self.active.sid):
                    p.clear_drawings()

    def _toggle_dark(self, flag: bool):
        theme.set_dark(flag)
        self.qs.setValue("dark", flag)
        app = cast(
            QtWidgets.QApplication | None,
            QtWidgets.QApplication.instance(),
        )
        if app is not None:
            app.setStyleSheet(theme.stylesheet())
        for p in self.panels:
            p.apply_theme()
        self._set_active(self.active)
        self.watch.refresh()

    # -------------------------------------------------------------- symbols
    def _search_for(self, panel):
        self._set_active(panel)
        dlg = SymbolSearchDialog(self)
        if dlg.exec() and dlg.selected:
            self._apply_symbol(dlg.selected)

    def _on_watch_symbol(self, d):
        self._apply_symbol(d)

    def _apply_symbol(self, s):
        targets = self.visible if self.link else [self.active]
        for p in targets:
            p.set_symbol(s["asset_class"], s["symbol_id"], s["symbol"],
                         s.get("name", ""), s.get("exchange", ""))

    # -------------------------------------------------------------- startup
    def _startup(self):
        raw = self.qs.value("panels")
        if isinstance(raw, str) and raw:
            try:
                for p, st in zip(self.panels, json.loads(raw)):
                    p.restore(st)
            except Exception:                         # noqa: BLE001
                pass
        self.watch.refresh()
        if not any(p.sid for p in self.visible):
            items = repo.get_watchlist()
            if items:
                i = items[0]
                self._apply_symbol(i)
            else:
                self._search_for(self.active)
        self._fill_empty()

    def closeEvent(self, e):
        self.qs.setValue("panels", json.dumps([p.state() for p in self.panels]))
        self.qs.setValue("layout", self.layout_mode)
        self.qs.setValue("link", self.link)
        super().closeEvent(e)
