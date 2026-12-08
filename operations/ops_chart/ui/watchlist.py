# operations/ops_chart/ui/watchlist.py
from pyqtgraph.Qt import QtCore, QtGui, QtWidgets

from config.logger import log
from operations.ops_chart import theme
from operations.ops_chart import repo
from operations.ops_chart.ui.search_dialog import SymbolSearchDialog

Signal = QtCore.Signal
ROLE = QtCore.Qt.ItemDataRole.UserRole


class WatchlistPanel(QtWidgets.QWidget):
    symbolActivated = Signal(dict)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.sections = []

        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(4, 4, 4, 4)

        top = QtWidgets.QHBoxLayout()
        title = QtWidgets.QLabel("<b>My List</b>")
        top.addWidget(title)
        top.addStretch(1)
        for text, tip, slot in (("＋", "Add symbol", self.add_symbol),
                                ("§", "Add section", self.add_section),
                                ("⟳", "Refresh quotes", self.refresh)):
            b = QtWidgets.QToolButton()
            b.setText(text)
            b.setToolTip(tip)
            b.clicked.connect(slot)
            top.addWidget(b)
        lay.addLayout(top)

        self.tree = QtWidgets.QTreeWidget()
        self.tree.setHeaderLabels(["Symbol", "Last", "Chg%"])
        self.tree.setIndentation(10)
        self.tree.setRootIsDecorated(True)
        self.tree.header().setStretchLastSection(False)
        self.tree.header().setSectionResizeMode(
            0, QtWidgets.QHeaderView.ResizeMode.Stretch)
        self.tree.setColumnWidth(1, 78)
        self.tree.setColumnWidth(2, 66)
        self.tree.setContextMenuPolicy(
            QtCore.Qt.ContextMenuPolicy.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self._menu)
        self.tree.itemClicked.connect(self._clicked)
        lay.addWidget(self.tree, 1)

    # ------------------------------------------------------------------
    def refresh(self):
        try:
            items = repo.get_watchlist()
            quotes = repo.get_quotes([(i["asset_class"], i["symbol_id"]) for i in items])
        except Exception as e:                       # noqa: BLE001
            log(f"❌ watchlist refresh failed: {e}")
            return
        T = theme.T
        order = list(dict.fromkeys([i["section"] for i in items] + self.sections))
        self.sections = order
        self.tree.clear()
        parents = {}
        for sec in order:
            p = QtWidgets.QTreeWidgetItem([sec.upper()])
            f = p.font(0)
            f.setBold(True)
            p.setFont(0, f)
            p.setForeground(0, QtGui.QBrush(QtGui.QColor(T["muted"])))
            p.setFlags(QtCore.Qt.ItemFlag.ItemIsEnabled)
            p.setData(0, ROLE, {"section": sec})
            self.tree.addTopLevelItem(p)
            parents[sec] = p
        for it in items:
            last, pct = quotes.get((it["asset_class"], it["symbol_id"]), (None, 0.0))
            row = QtWidgets.QTreeWidgetItem([
                it["symbol"],
                f"{last:,.2f}" if last is not None else "–",
                f"{pct:+.2f}%" if last is not None else ""])
            row.setData(0, ROLE, it)
            row.setToolTip(0, it["name"] or "")
            for c in (1, 2):
                row.setTextAlignment(
                    c,
                    QtCore.Qt.AlignmentFlag.AlignRight
                    | QtCore.Qt.AlignmentFlag.AlignVCenter,
                )
            col = QtGui.QBrush(QtGui.QColor(T["up"] if pct >= 0 else T["down"]))
            row.setForeground(1, col)
            row.setForeground(2, col)
            parents[it["section"]].addChild(row)
        self.tree.expandAll()

    def _clicked(self, item, column):
        del column
        d = item.data(0, ROLE)
        if d and "symbol_id" in d:
            self.symbolActivated.emit(d)

    # ------------------------------------------------------------------
    def add_section(self):
        name, ok = QtWidgets.QInputDialog.getText(self, "New section", "Section name:")
        if ok and name.strip():
            self.sections.append(name.strip())
            self.refresh()

    def add_symbol(self, section=None):
        dlg = SymbolSearchDialog(self, "Add to watchlist")
        if not dlg.exec() or not dlg.selected:
            return
        s = dlg.selected
        if not isinstance(section, str):
            secs = self.sections or ["WATCHLIST"]
            section, ok = QtWidgets.QInputDialog.getItem(
                self, "Section", "Add to section:", secs, 0, True)
            if not ok:
                return
        repo.add_item(section, s["asset_class"], s["symbol_id"], s["symbol"], s["name"])
        self.refresh()

    def _menu(self, pos):
        item = self.tree.itemAt(pos)
        if item is None:
            return
        d = item.data(0, ROLE) or {}
        m = QtWidgets.QMenu(self)
        if "item_id" in d:
            mv = m.addMenu("Move to section")
            for sec in self.sections:
                mv.addAction(sec).triggered.connect(
                    lambda _=False, s=sec: (repo.move_item(d["item_id"], s), self.refresh()))
            m.addAction("Remove").triggered.connect(
                lambda: (repo.remove_item(d["item_id"]), self.refresh()))
        elif "section" in d:
            m.addAction("Add symbol here").triggered.connect(
                lambda: self.add_symbol(d["section"]))
        m.exec(self.tree.viewport().mapToGlobal(pos))
