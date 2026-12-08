# operations/ops_chart/ui/chart_items.py
"""Custom pyqtgraph items: candlesticks, bars and a date axis."""

import numpy as np
import pandas as pd
import pyqtgraph as pg
from pyqtgraph.Qt import QtCore, QtGui

from operations.ops_chart import theme


class DateAxis(pg.AxisItem):
    """X axis in bar-index space (no weekend gaps) that prints dates."""

    def __init__(self, dates: pd.DatetimeIndex, **kw):
        super().__init__(**kw)
        self.dates = dates

    def tickStrings(self, values, scale, spacing):
        out, n = [], len(self.dates)
        for v in values:
            i = int(round(v))
            if 0 <= i < n:
                ts = self.dates[i]
                out.append(ts.strftime("%b '%y") if spacing >= 15 else ts.strftime("%d %b"))
            else:
                out.append("")
        return out


class CandleItem(pg.GraphicsObject):
    def __init__(self):
        super().__init__()
        self.o = self.h = self.l = self.c = np.empty(0)
        self.pic = QtGui.QPicture()

    def set_data(self, o, h, l, c):
        self.o, self.h, self.l, self.c = (np.asarray(a, float) for a in (o, h, l, c))
        self._render()
        self.informViewBoundsChanged()
        self.update()

    def _render(self):
        self.pic = QtGui.QPicture()
        p = QtGui.QPainter(self.pic)
        w = 0.34
        for i in range(len(self.c)):
            o, h, l, c = self.o[i], self.h[i], self.l[i], self.c[i]
            if np.isnan(c):
                continue
            col = theme.T["up"] if c >= o else theme.T["down"]
            p.setPen(pg.mkPen(col))
            p.setBrush(pg.mkBrush(col))
            p.drawLine(QtCore.QPointF(i, l), QtCore.QPointF(i, h))
            p.drawRect(QtCore.QRectF(i - w, o, 2 * w, c - o))
        p.end()

    def paint(self, p, *args):
        p.drawPicture(0, 0, self.pic)

    def boundingRect(self):
        return QtCore.QRectF(self.pic.boundingRect())

    def dataBounds(self, ax, frac=1.0, orthoRange=None):
        n = len(self.c)
        if n == 0:
            return (None, None)
        if ax == 0:
            return (-0.5, n - 0.5)
        lo, hi = 0, n
        if orthoRange is not None:
            lo = max(0, int(orthoRange[0]))
            hi = min(n, int(orthoRange[1]) + 2)
        if hi <= lo:
            return (None, None)
        return (float(np.nanmin(self.l[lo:hi])), float(np.nanmax(self.h[lo:hi])))


class BarsItem(pg.GraphicsObject):
    """Vertical bars from zero (volume, MACD histogram)."""

    def __init__(self, heights, colors):
        super().__init__()
        self.hgt = np.asarray(heights, float)
        self.colors = colors            # list[str|QColor], one per bar
        self.pic = QtGui.QPicture()
        p = QtGui.QPainter(self.pic)
        w = 0.34
        for i, h in enumerate(self.hgt):
            if np.isnan(h):
                continue
            col = pg.mkColor(self.colors[i])
            p.setPen(QtCore.Qt.NoPen)
            p.setBrush(pg.mkBrush(col))
            p.drawRect(QtCore.QRectF(i - w, 0, 2 * w, h))
        p.end()

    def paint(self, p, *args):
        p.drawPicture(0, 0, self.pic)

    def boundingRect(self):
        return QtCore.QRectF(self.pic.boundingRect())

    def dataBounds(self, ax, frac=1.0, orthoRange=None):
        n = len(self.hgt)
        if n == 0 or np.all(np.isnan(self.hgt)):
            return (None, None)
        if ax == 0:
            return (-0.5, n - 0.5)
        lo, hi = 0, n
        if orthoRange is not None:
            lo = max(0, int(orthoRange[0]))
            hi = min(n, int(orthoRange[1]) + 2)
        seg = self.hgt[lo:hi]
        if seg.size == 0 or np.all(np.isnan(seg)):
            return (None, None)
        return (min(0.0, float(np.nanmin(seg))), max(0.0, float(np.nanmax(seg))))
