# operations/ops_chart/ui/search_dialog.py
from pyqtgraph.Qt import QtCore, QtWidgets

from operations.ops_chart import repo
from config.db_config import ASSET_CHOICE_MAP


class SymbolSearchDialog(QtWidgets.QDialog):
    _last_prefix = None

    def __init__(self, parent=None, title="Symbol Search"):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.resize(520, 460)
        self.selected = None

        lay = QtWidgets.QVBoxLayout(self)
        self.combo = QtWidgets.QComboBox()
        for label, prefix in ASSET_CHOICE_MAP.items():
            self.combo.addItem(label, prefix)
        if SymbolSearchDialog._last_prefix:
            i = self.combo.findData(SymbolSearchDialog._last_prefix)
            self.combo.setCurrentIndex(max(i, 0))
        self.edit = QtWidgets.QLineEdit()
        self.edit.setPlaceholderText("Search symbol or company name…")
        self.list = QtWidgets.QListWidget()
        lay.addWidget(self.combo)
        lay.addWidget(self.edit)
        lay.addWidget(self.list, 1)

        self.timer = QtCore.QTimer(self, singleShot=True, interval=180)
        self.timer.timeout.connect(self._search)
        self.edit.textChanged.connect(lambda *_: self.timer.start())
        self.combo.currentIndexChanged.connect(self._search)
        self.list.itemDoubleClicked.connect(lambda *_: self.accept())
        self.edit.returnPressed.connect(self._enter)
        self._search()
        self.edit.setFocus()

    def _enter(self):
        if self.list.currentItem() is None and self.list.count():
            self.list.setCurrentRow(0)
        self.accept()

    def _search(self):
        prefix = self.combo.currentData()
        self.list.clear()
        try:
            rows = repo.search_symbols(prefix, self.edit.text())
        except Exception as e:                       # noqa: BLE001
            self.list.addItem(f"Error: {e}")
            return
        for r in rows:
            it = QtWidgets.QListWidgetItem(
                f"{r['symbol']:<14} {r['name'] or ''}   [{r['exchange'] or ''}]")
            it.setData(QtCore.Qt.ItemDataRole.UserRole, dict(
                asset_class=prefix, symbol_id=r["symbol_id"], symbol=r["symbol"],
                name=r["name"] or "", exchange=r["exchange"] or ""))
            self.list.addItem(it)
        if self.list.count():
            self.list.setCurrentRow(0)

    def accept(self):
        it = self.list.currentItem()
        if it is None or it.data(QtCore.Qt.ItemDataRole.UserRole) is None:
            return
        self.selected = it.data(QtCore.Qt.ItemDataRole.UserRole)
        SymbolSearchDialog._last_prefix = self.selected["asset_class"]
        super().accept()
