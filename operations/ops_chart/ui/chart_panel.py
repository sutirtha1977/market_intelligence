# operations/ops_chart/ui/chart_panel.py
"""One chart: price + volume + indicator panes, crosshair, drawing tools."""

from functools import partial
from typing import Any

import numpy as np
import pandas as pd
import pyqtgraph as pg
from pyqtgraph.Qt import QtCore, QtGui, QtWidgets

from config.logger import log
from operations.ops_chart import theme
from operations.ops_chart import repo
from config.constants import TF_LABELS, TIMEFRAMES
from operations.ops_chart.ui.chart_items import BarsItem, CandleItem, DateAxis

Signal = QtCore.Signal

# ----------------------------------------------------------------------------
# Indicator registry — every column comes straight from your *_indicators table
# ----------------------------------------------------------------------------
OVERLAYS = {
    "EMA 3": [("ema_3", "#f06292")],
    "EMA 5": [("ema_5", "#ba68c8")],
    "EMA 7": [("ema_7", "#7986cb")],
    "EMA 9": [("ema_9", "#2962ff")],
    "EMA 10": [("ema_10", "#00acc1")],
    "SMA 20": [("sma_20", "#ff9800")],
    "SMA 50": [("sma_50", "#43a047")],
    "SMA 100": [("sma_100", "#8d6e63")],
    "SMA 200": [("sma_200", "#212121")],
    "Bollinger Bands": [("bb_upper", "#ef5350"), ("bb_middle", "#2962ff"),
                        ("bb_lower", "#26a69a")],
    "Supertrend": "supertrend",           # special-cased (two colours)
}

PANES = {
    "RSI 14": dict(lines=[("rsi_14", "#7e57c2")], levels=[30, 50, 70], yr=(0, 100)),
    "RSI Combo": dict(lines=[("rsi_3", "#9e9e9e"), ("rsi_9", "#212121"),
                             ("rsi_14", "#7e57c2"), ("ema_rsi_9_3", "#43a047"),
                             ("ema_rsi_9_5", "#ef5350"), ("wma_rsi_9_21", "#ff9800")],
                      levels=[30, 50, 70], yr=(0, 100)),
    "MACD": dict(lines=[("macd", "#2962ff"), ("macd_signal", "#ff9800")],
                 hist="macd_hist", levels=[0]),
    "MACD Ext": dict(lines=[("macd_ext", "#2962ff"), ("macd_ext_signal", "#ff9800")],
                     hist="macd_ext_hist", levels=[0]),
    "MACD Fix": dict(lines=[("macd_fix", "#2962ff"), ("macd_fix_signal", "#ff9800")],
                     hist="macd_fix_hist", levels=[0]),
    "Stochastic": dict(lines=[("stoch_k", "#2962ff"), ("stoch_d", "#ff9800")],
                       levels=[20, 80], yr=(0, 100)),
    "Fast Stochastic": dict(lines=[("stochf_k", "#2962ff"), ("stochf_d", "#ff9800")],
                            levels=[20, 80], yr=(0, 100)),
    "Stoch RSI": dict(lines=[("stochrsi_k", "#2962ff"), ("stochrsi_d", "#ff9800")],
                      levels=[20, 80], yr=(0, 100)),
    "ADX / DI": dict(lines=[("adx_14", "#212121"), ("plus_di_14", "#26a69a"),
                            ("minus_di_14", "#ef5350")], levels=[20, 40]),
    "ATR 14": dict(lines=[("atr_14", "#ff9800")]),
    "MFI 14": dict(lines=[("mfi_14", "#7e57c2")], levels=[20, 80], yr=(0, 100)),
    "ROC 10": dict(lines=[("roc_10", "#2962ff")], levels=[0]),
    "Williams %R": dict(lines=[("willr_14", "#7e57c2")], levels=[-20, -80],
                        yr=(-100, 0)),
    "OBV": dict(lines=[("obv", "#2962ff")]),
    "Relative Strength": dict(lines=[("rs", "#2962ff"), ("rs_ma", "#ef5350")]),
}

FIB_LEVELS = [0, 0.236, 0.382, 0.5, 0.618, 0.786, 1]


def _fmt_vol(v):
    if v is None or np.isnan(v):
        return "–"
    for div, suf in ((1e9, "B"), (1e7, "Cr"), (1e5, "L"), (1e3, "K")):
        if abs(v) >= div:
            return f"{v / div:.2f}{suf}"
    return f"{v:.0f}"


class ChartPanel(QtWidgets.QFrame):
    activated = Signal(object)
    symbolRequested = Signal(object)
    toolDone = Signal()

    def __init__(self, tf="D", parent=None):
        super().__init__(parent)
        self.setObjectName("ChartPanel")
        self.setFrameShape(QtWidgets.QFrame.Shape.StyledPanel)

        self.prefix = None
        self.sid = None
        self.symbol = self.name = self.exchange = ""
        self.tf = tf
        self.overlays = ["EMA 9", "SMA 50", "SMA 200"]
        self.panes = ["RSI Combo"]

        self.df = None
        self._np = {}
        self._dates = pd.DatetimeIndex([])
        self.plots, self.vlines, self.hlines = [], [], []
        self.price_plot = None
        self._legend = []

        self.tool = None
        self.magnet = False
        self._anchor = None
        self._preview = []
        self.drawings = []

        self._build_ui()
        self.setActive(False)

    # ------------------------------------------------------------------ UI
    def _build_ui(self):
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(2, 2, 2, 2)
        lay.setSpacing(2)

        bar = QtWidgets.QHBoxLayout()
        self.btn_symbol = QtWidgets.QPushButton("Select symbol…")
        self.btn_symbol.setStyleSheet("font-weight:600; font-size:13px;")
        self.btn_symbol.clicked.connect(lambda: self.symbolRequested.emit(self))
        bar.addWidget(self.btn_symbol)

        self.tf_group = QtWidgets.QButtonGroup(self)
        self.tf_buttons = {}
        for key in TIMEFRAMES:
            b = QtWidgets.QToolButton()
            b.setText(TF_LABELS[key])
            b.setCheckable(True)
            b.clicked.connect(partial(self.set_timeframe, key))
            self.tf_group.addButton(b)
            self.tf_buttons[key] = b
            bar.addWidget(b)

        self.btn_ind = QtWidgets.QToolButton()
        self.btn_ind.setText("ƒx Indicators")
        self.btn_ind.setPopupMode(QtWidgets.QToolButton.ToolButtonPopupMode.InstantPopup)
        self.btn_ind.setMenu(self._indicator_menu())
        bar.addWidget(self.btn_ind)
        bar.addStretch(1)
        lay.addLayout(bar)

        self.header = QtWidgets.QLabel()
        self.header.setTextFormat(QtCore.Qt.TextFormat.RichText)
        self.header.setStyleSheet("font-size:11px; padding:0 4px;")
        lay.addWidget(self.header)

        self.glw: Any = pg.GraphicsLayoutWidget()
        self.glw.ci.layout.setContentsMargins(0, 0, 0, 0)
        self.glw.ci.layout.setHorizontalSpacing(1)
        self.glw.ci.layout.setVerticalSpacing(1)
        self.glw.ci.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self.glw, 1)
        sc = self.glw.scene()
        sc.sigMouseMoved.connect(self._on_move)
        sc.sigMouseClicked.connect(self._on_click)

        self._sync_tf_buttons()

    def _indicator_menu(self):
        m = QtWidgets.QMenu(self)
        m.addSection("Overlays")
        self._ind_actions = {}
        for name in OVERLAYS:
            a = m.addAction(name)
            a.setCheckable(True)
            a.setChecked(name in self.overlays)
            a.toggled.connect(partial(self._toggle, "overlay", name))
            self._ind_actions[("overlay", name)] = a
        m.addSection("Panes")
        for name in PANES:
            a = m.addAction(name)
            a.setCheckable(True)
            a.setChecked(name in self.panes)
            a.toggled.connect(partial(self._toggle, "pane", name))
            self._ind_actions[("pane", name)] = a
        return m

    def _toggle(self, kind, name, checked):
        lst = self.overlays if kind == "overlay" else self.panes
        if checked and name not in lst:
            lst.append(name)
        elif not checked and name in lst:
            lst.remove(name)
        self._build(keep_range=True)

    def _sync_tf_buttons(self):
        for k, b in self.tf_buttons.items():
            b.setChecked(k == self.tf)

    def setActive(self, flag):
        col = theme.T["accent"] if flag else theme.T["border"]
        self.setStyleSheet(
            f"#ChartPanel {{ border:2px solid {col}; }}")

    # ------------------------------------------------------------ state I/O
    def state(self):
        return dict(prefix=self.prefix, sid=self.sid, symbol=self.symbol,
                    name=self.name, exchange=self.exchange, tf=self.tf,
                    overlays=self.overlays, panes=self.panes)

    def restore(self, s):
        self.tf = s.get("tf", self.tf)
        self.overlays = list(s.get("overlays", self.overlays))
        self.panes = list(s.get("panes", self.panes))
        for (kind, name), a in self._ind_actions.items():
            a.blockSignals(True)
            a.setChecked(name in (self.overlays if kind == "overlay" else self.panes))
            a.blockSignals(False)
        self._sync_tf_buttons()
        if s.get("prefix") and s.get("sid"):
            self.set_symbol(s["prefix"], s["sid"], s.get("symbol", ""),
                            s.get("name", ""), s.get("exchange", ""))

    # ----------------------------------------------------------------- data
    def set_symbol(self, prefix, sid, symbol, name="", exchange=""):
        self.prefix, self.sid = prefix, sid
        self.symbol, self.name, self.exchange = symbol, name or "", exchange or ""
        self.btn_symbol.setText(symbol)
        self.reload(load_drawings=True)

    def set_timeframe(self, tf):
        self.tf = tf
        self._sync_tf_buttons()
        self.reload(load_drawings=False)

    def reload(self, load_drawings=True):
        if self.sid is None:
            return
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
        try:
            self.df = repo.load_bars(self.prefix, self.sid, self.tf)
            if load_drawings:
                self.drawings = [dict(d, items=[]) for d in
                                 repo.load_drawings(self.prefix, self.sid)]
        except Exception as e:                      # noqa: BLE001
            log(f"❌ chart load failed: {e}")
            self.df = None
            self.header.setText(f"<span style='color:{theme.T['down']}'>Load error: {e}</span>")
            return
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
        self._build(keep_range=False)

    def apply_theme(self):
        self.setActive(False)
        self._build(keep_range=True)

    # ---------------------------------------------------------------- build
    def _style_plot(self, p, last, n):
        T = theme.T
        p.showAxis("right")
        p.hideAxis("left")
        ax = p.getAxis("right")
        ax.setWidth(66)
        ax.setPen(T["grid"])
        ax.setTextPen(T["fg"])
        p.showGrid(x=True, y=True, alpha=0.12)
        p.setMenuEnabled(False)
        if last:
            p.showAxis("bottom")
            b = p.getAxis("bottom")
            b.setPen(T["grid"])
            b.setTextPen(T["fg"])
        else:
            p.hideAxis("bottom")
        p.vb.setLimits(xMin=-5, xMax=n + 80)

    def _build(self, keep_range=False):
        old = None
        if keep_range and self.price_plot is not None:
            old = self.price_plot.vb.viewRange()[0]
        self._cancel_drawing()
        self.glw.clear()
        self.glw.setBackground(theme.T["bg"])
        self.plots, self.vlines, self.hlines = [], [], []
        self.price_plot = None
        self._legend = []
        df = self.df
        if df is None or df.empty:
            self.header.setText("No data for this symbol / timeframe")
            return

        T = theme.T
        n = len(df)
        x = np.arange(n)
        self._dates = pd.DatetimeIndex(df["date"])
        self._np = {c: df[c].to_numpy(float) for c in df.columns
                    if c != "date" and df[c].dtype != object and df[c].dtype != bool}
        o, h, l, c = (self._np[k] for k in ("open", "high", "low", "close"))
        v = self._np["volume"]

        kinds = ["price", "volume"] + [p for p in self.panes if p in PANES]
        stretch = []
        for row, kind in enumerate(kinds):
            last = row == len(kinds) - 1
            axis_items = {"bottom": DateAxis(self._dates, orientation="bottom")} if last else None
            p = self.glw.addPlot(row=row, col=0, axisItems=axis_items)
            self._style_plot(p, last, n)
            if row:
                p.setXLink(self.plots[0])
            self.plots.append(p)

            vl = pg.InfiniteLine(angle=90, movable=False,
                                 pen=pg.mkPen(T["cross"], style=QtCore.Qt.PenStyle.DotLine))
            hl = pg.InfiniteLine(angle=0, movable=False,
                                 pen=pg.mkPen(T["cross"], style=QtCore.Qt.PenStyle.DotLine))
            for ln in (vl, hl):
                p.addItem(ln, ignoreBounds=True)
                ln.hide()
            self.vlines.append(vl)
            self.hlines.append(hl)

            if kind == "price":
                self.price_plot = p
                stretch.append(6)
                self._fill_price(p, x, o, h, l, c)
            elif kind == "volume":
                stretch.append(1.3)
                cols = [QtGui.QColor(T["up"] if c[i] >= o[i] else T["down"])
                        for i in range(n)]
                for q in cols:
                    q.setAlpha(110)
                p.addItem(BarsItem(v, cols))
                p.vb.setAutoVisible(y=True)
                p.vb.enableAutoRange(axis=pg.ViewBox.YAxis)
                self._legend.append(("Vol", "volume", T["muted"]))
            else:
                stretch.append(2.2)
                self._fill_indicator(p, x, kind, PANES[kind])

        for r, s in enumerate(stretch):
            self.glw.ci.layout.setRowStretchFactor(r, int(s * 10))

        first = self.plots[0]
        if old:
            first.setXRange(old[0], old[1], padding=0)
        else:
            first.setXRange(max(-2, n - 130), n + 6, padding=0)

        self._place_drawings()
        self._update_header(n - 1)

    def _fill_price(self, p, x, o, h, l, c):
        T = theme.T
        candles = CandleItem()
        candles.set_data(o, h, l, c)
        p.addItem(candles)
        p.vb.setAutoVisible(y=True)
        p.vb.enableAutoRange(axis=pg.ViewBox.YAxis)

        for name in self.overlays:
            spec = OVERLAYS.get(name)
            if spec == "supertrend":
                st = self._np.get("supertrend")
                dr = self._np.get("supertrend_direction")
                if st is not None and dr is not None:
                    p.plot(x, np.where(dr > 0, st, np.nan), connect="finite",
                           pen=pg.mkPen(T["up"], width=1.6))
                    p.plot(x, np.where(dr < 0, st, np.nan), connect="finite",
                           pen=pg.mkPen(T["down"], width=1.6))
                    self._legend.append(("Supertrend", "supertrend", T["up"]))
                continue
            if not isinstance(spec, list):
                continue
            for col, color in spec:
                if col in self._np:
                    p.plot(x, self._np[col], connect="finite",
                           pen=pg.mkPen(color, width=1.3))
                    self._legend.append((name if len(spec) == 1 else col, col, color))

        up = c[-1] >= o[-1]
        col = T["up"] if up else T["down"]
        p.addItem(pg.InfiniteLine(
            pos=float(c[-1]), angle=0, movable=False,
            pen=pg.mkPen(col, style=QtCore.Qt.PenStyle.DashLine, width=1),
            label="{value:.2f}",
            labelOpts=dict(position=0.985, color="#ffffff", fill=col, movable=False)),
            ignoreBounds=True)

    def _fill_indicator(self, p, x, name, cfg):
        T = theme.T
        self._legend.append((name, None, T["muted"]))
        if "hist" in cfg and cfg["hist"] in self._np:
            hv = self._np[cfg["hist"]]
            cols = [T["up"] if (not np.isnan(a) and a >= 0) else T["down"] for a in hv]
            p.addItem(BarsItem(hv, cols))
        for col, color in cfg["lines"]:
            if col in self._np:
                p.plot(x, self._np[col], connect="finite", pen=pg.mkPen(color, width=1.3))
                self._legend.append((col, col, color))
        for lv in cfg.get("levels", []):
            p.addItem(pg.InfiniteLine(
                pos=lv, angle=0, movable=False,
                pen=pg.mkPen(T["muted"], style=QtCore.Qt.PenStyle.DashLine, width=1)),
                ignoreBounds=True)
        if "yr" in cfg:
            p.setYRange(*cfg["yr"], padding=0.03)
            p.vb.setMouseEnabled(y=False)
        else:
            p.vb.setAutoVisible(y=True)
            p.vb.enableAutoRange(axis=pg.ViewBox.YAxis)

    # -------------------------------------------------------------- header
    def _update_header(self, idx):
        if not self._np:
            return
        T = theme.T
        n = len(self._dates)
        i = int(np.clip(idx, 0, n - 1))
        o, h, l, c = (self._np[k][i] for k in ("open", "high", "low", "close"))
        prev = self._np["close"][i - 1] if i > 0 else c
        chg = c - prev
        pct = chg / prev * 100 if prev else 0
        col = T["up"] if chg >= 0 else T["down"]
        date = self._dates[i].strftime("%a %d %b %Y")
        line1 = (f"<b style='font-size:13px'>{self.name or self.symbol}</b> "
                 f"<span style='color:{T['muted']}'>· {TF_LABELS[self.tf]} · "
                 f"{self.exchange} · {date}</span> &nbsp; "
                 f"O<span style='color:{col}'>{o:,.2f}</span> "
                 f"H<span style='color:{col}'>{h:,.2f}</span> "
                 f"L<span style='color:{col}'>{l:,.2f}</span> "
                 f"C<span style='color:{col}'>{c:,.2f}</span> "
                 f"<span style='color:{col}'>{chg:+,.2f} ({pct:+.2f}%)</span>")
        parts = []
        for label, col_name, color in self._legend:
            if col_name is None:
                parts.append(f"<b style='color:{T['muted']}'>{label}</b>")
                continue
            val = self._np.get(col_name)
            if val is None:
                continue
            x = val[i]
            txt = _fmt_vol(x) if col_name == "volume" else ("–" if np.isnan(x) else f"{x:,.2f}")
            parts.append(f"<span style='color:{color}'>{label} {txt}</span>")
        self.header.setText(line1 + "<br>" + " &nbsp; ".join(parts))

    # ------------------------------------------------------------ crosshair
    def _on_move(self, pos):
        if not self.plots:
            return
        for i, p in enumerate(self.plots):
            if p.sceneBoundingRect().contains(pos):
                mp = p.vb.mapSceneToView(pos)
                idx = int(round(mp.x()))
                for vl in self.vlines:
                    vl.setPos(idx)
                    vl.show()
                for j, hl in enumerate(self.hlines):
                    if j == i:
                        hl.setPos(mp.y())
                        hl.show()
                    else:
                        hl.hide()
                self._update_header(idx)
                if self._anchor is not None and p is self.price_plot:
                    self._update_preview(mp)
                return
        for ln in self.vlines + self.hlines:
            ln.hide()

    # --------------------------------------------------------------- drawing
    def set_tool(self, tool):
        self.tool = tool
        self._cancel_drawing()
        self.glw.setCursor(
            QtCore.Qt.CursorShape.CrossCursor if tool
            else QtCore.Qt.CursorShape.ArrowCursor)

    def _snap(self, x, y):
        if not self.magnet or not self._np:
            return x, y
        i = int(np.clip(round(x), 0, len(self._dates) - 1))
        cands = [self._np[k][i] for k in ("open", "high", "low", "close")]
        return float(i), float(min(cands, key=lambda v: abs(v - y)))

    def _on_click(self, ev):
        self.activated.emit(self)
        if (self.tool is None or self.price_plot is None
                or ev.button() != QtCore.Qt.MouseButton.LeftButton):
            return
        pos = ev.scenePos()
        if not self.price_plot.sceneBoundingRect().contains(pos):
            return
        mp = self.price_plot.vb.mapSceneToView(pos)
        x, y = self._snap(mp.x(), mp.y())
        ev.accept()
        if self.tool == "hline":
            self._finish("hline", [(x, y)])
        elif self._anchor is None:
            self._anchor = (x, y)
        else:
            self._finish(self.tool, [self._anchor, (x, y)])

    def _update_preview(self, mp):
        self._remove_items(self._preview)
        x, y = self._snap(mp.x(), mp.y())
        self._preview = self._render(self.tool, [self._anchor, (x, y)], dashed=True)

    def _cancel_drawing(self):
        self._remove_items(self._preview)
        self._preview = []
        self._anchor = None

    def _finish(self, kind, pts):
        self._cancel_drawing()
        db_pts = [self._to_db(x, y) for x, y in pts]
        try:
            did = repo.save_drawing(self.prefix, self.sid, kind, db_pts)
        except Exception as e:                      # noqa: BLE001
            log(f"❌ saving drawing failed: {e}")
            did = None
        self.drawings.append(dict(id=did, kind=kind, pts=db_pts,
                                  items=self._render(kind, pts)))
        self.toolDone.emit()

    def _to_db(self, x, y):
        n = len(self._dates)
        r = int(round(x))
        i = int(np.clip(r, 0, n - 1))
        return {"d": self._dates[i].strftime("%Y-%m-%d"), "p": float(y),
                "k": max(0, r - (n - 1))}

    def _from_db(self, pt):
        n = len(self._dates)
        i = min(int(self._dates.searchsorted(pd.Timestamp(pt["d"]))), n - 1)
        return float(i + pt.get("k", 0)), float(pt["p"])

    def _place_drawings(self):
        if self.price_plot is None:
            return
        for rec in self.drawings:
            pts = [self._from_db(p) for p in rec["pts"]]
            rec["items"] = self._render(rec["kind"], pts)

    def _remove_items(self, items):
        if self.price_plot is None:
            return
        for it in items:
            try:
                self.price_plot.removeItem(it)
            except Exception:                       # noqa: BLE001
                pass

    def _render(self, kind, pts, dashed=False):
        p = self.price_plot
        if p is None:
            return []
        T = theme.T
        style = QtCore.Qt.PenStyle.DashLine if dashed else QtCore.Qt.PenStyle.SolidLine
        pen = pg.mkPen(T["draw"], width=2, style=style)
        (x1, y1), (x2, y2) = pts[0], pts[-1]
        items = []
        if kind == "hline":
            it = pg.InfiniteLine(pos=y1, angle=0, movable=False, pen=pen,
                                 label="{value:.2f}",
                                 labelOpts=dict(position=0.04, color=T["draw"]))
            items.append(it)
        elif kind == "trend":
            items.append(pg.PlotCurveItem([x1, x2], [y1, y2], pen=pen))
        elif kind == "rect":
            r = QtWidgets.QGraphicsRectItem(QtCore.QRectF(
                min(x1, x2), min(y1, y2), abs(x2 - x1), abs(y2 - y1)))
            r.setPen(pen)
            fill = QtGui.QColor(T["draw"])
            fill.setAlpha(35)
            r.setBrush(QtGui.QBrush(fill))
            items.append(r)
        elif kind == "fib":
            for lv in FIB_LEVELS:
                ly = y1 + (y2 - y1) * lv
                items.append(pg.PlotCurveItem(
                    [x1, x2], [ly, ly],
                    pen=pg.mkPen(T["draw"], width=1, style=style)))
                t = pg.TextItem(f"{lv:g}  ({ly:,.2f})", color=T["draw"], anchor=(0, 1))
                t.setPos(min(x1, x2), ly)
                items.append(t)
        for it in items:
            p.addItem(it, ignoreBounds=True)
        return items

    def delete_last_drawing(self):
        if not self.drawings:
            return
        rec = self.drawings.pop()
        self._remove_items(rec["items"])
        if rec.get("id"):
            repo.delete_drawing(rec["id"])

    def clear_drawings(self):
        for rec in self.drawings:
            self._remove_items(rec["items"])
        self.drawings = []
        if self.sid is not None:
            repo.clear_drawings(self.prefix, self.sid)
