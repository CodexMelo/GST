"""Seleção e gerenciamento de regiões da tela."""
from __future__ import annotations

import logging
from typing import List, Dict, Callable, Optional

from PySide6.QtCore import Qt, QRect, QPoint, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QWidget, QApplication

log = logging.getLogger(__name__)


class RegionSelector(QWidget):
    """Overlay fullscreen para selecionar um retângulo com o mouse."""
    region_selected = Signal(int, int, int, int)

    def __init__(self):
        super().__init__()
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setCursor(Qt.CrossCursor)
        self._start = None
        self._end = None
        self._selecting = False
        geo = QApplication.primaryScreen().virtualGeometry() if QApplication.primaryScreen() else None
        if geo:
            self.setGeometry(geo)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._start = event.pos()
            self._end = event.pos()
            self._selecting = True
            self.update()

    def mouseMoveEvent(self, event):
        if self._selecting:
            self._end = event.pos()
            self.update()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self._selecting:
            self._selecting = False
            if self._start and self._end:
                x1 = min(self._start.x(), self._end.x())
                y1 = min(self._start.y(), self._end.y())
                x2 = max(self._start.x(), self._end.x())
                y2 = max(self._start.y(), self._end.y())
                w = x2 - x1
                h = y2 - y1
                if w > 5 and h > 5:
                    gx = self.x() + x1
                    gy = self.y() + y1
                    self.region_selected.emit(gx, gy, w, h)
            self.close()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(0, 0, 0, 80))
        if self._start and self._end:
            x1 = min(self._start.x(), self._end.x())
            y1 = min(self._start.y(), self._end.y())
            x2 = max(self._start.x(), self._end.x())
            y2 = max(self._start.y(), self._end.y())
            rect = QRect(x1, y1, x2 - x1, y2 - y1)
            painter.fillRect(rect, QColor(255, 255, 255, 40))
            painter.setPen(QPen(QColor(0, 255, 0), 2))
            painter.drawRect(rect)
        painter.end()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self.close()


class RegionManager:
    def __init__(self, settings=None):
        self.settings = settings
        self.regions: List[Dict] = []
        self._load()

    def _load(self):
        if not self.settings:
            return
        try:
            data = self.settings.get("ocr", "regions", default=[])
            if isinstance(data, list):
                self.regions = [dict(r) for r in data]
        except Exception:
            log.exception("Falha ao carregar regiões")
            self.regions = []

    def save(self):
        if self.settings:
            try:
                self.settings.set("ocr", "regions", value=self.regions, save=False)
            except Exception:
                log.exception("Falha ao salvar regiões")

    def add(self, name: str, x: int, y: int, w: int, h: int):
        self.regions.append({"name": name, "x": int(x), "y": int(y), "w": int(w), "h": int(h), "enabled": True})
        self.save()

    def remove(self, idx: int):
        if 0 <= idx < len(self.regions):
            self.regions.pop(idx)
            self.save()

    def update(self, idx: int, **kw):
        if 0 <= idx < len(self.regions):
            self.regions[idx].update(kw)
            self.save()

    def toggle(self, idx: int):
        if 0 <= idx < len(self.regions):
            self.regions[idx]["enabled"] = not self.regions[idx].get("enabled", True)
            self.save()

    def all_enabled(self) -> List[Dict]:
        return [r for r in self.regions if r.get("enabled", True)]
